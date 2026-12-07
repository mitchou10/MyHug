import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { useDeleteAnswer, usePutAnswer, type CellDraft } from './api/tasks'
import type { ApiRow, ApiSchemaColumn, ApiTask } from './api/types'
import { matchesFormat } from './format'
import { color } from './ui'

interface Draft { issue: string; corrected: string; reason: string }

/**
 * The review of one row of a table: for each column, whether its cell has a problem, which one, what it should be and
 * why. Only the cells with a problem are sent. The corrected value is checked against the formats of its column to
 * warn: the server checks too, and keeps what was written.
 */
export function CellReviewDialog({ task, split, row, columns, schema, onClose }: { task: ApiTask; split: string; row: ApiRow; columns: string[]; schema: ApiSchemaColumn[]; onClose: () => void }) {
  const { t } = useTranslation()
  const put = usePutAnswer(task.id)
  const remove = useDeleteAnswer(task.id)
  const [drafts, setDrafts] = useState<Record<string, Draft>>(() =>
    Object.fromEntries(((row.mine ?? row.proposal?.answer)?.cells ?? []).map((c) => [c.column, { issue: c.issueLabelId, corrected: c.correctedValue ?? '', reason: c.reason ?? '' }])))
  const open = task.canAnnotate && task.status === 'open'
  const busy = put.isPending || remove.isPending
  const flagged = columns.filter((c) => drafts[c]?.issue)
  const patch = (column: string, p: Partial<Draft>) => setDrafts({ ...drafts, [column]: { ...(drafts[column] ?? { issue: '', corrected: '', reason: '' }), ...p } })

  const save = () => {
    const cells: CellDraft[] = flagged.map((c) => ({ column: c, issueLabelId: drafts[c].issue, correctedValue: drafts[c].corrected.trim() || null, reason: drafts[c].reason.trim() || null }))
    put.mutate({ split, rowIndex: row.rowIndex, cells, proposalId: row.proposal?.id }, { onSuccess: onClose })
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{t('datasets.annotation.api.table.reviewOf', { n: row.rowIndex + 1 })}</DialogTitle>
          <DialogDescription>{t('datasets.annotation.api.table.reviewHint')}</DialogDescription>
        </DialogHeader>
        <ul className="max-h-[55vh] space-y-2 overflow-y-auto pr-1">
          {columns.map((column, i) => {
            const draft = drafts[column]
            const reference = schema.find((c) => c.name === column)
            const mismatch = !!draft?.corrected.trim() && !!reference && !matchesFormat(draft.corrected.trim(), reference)
            return (
              <li key={column} className={cn('grid gap-2 rounded-lg border p-2.5 sm:grid-cols-[10rem_1fr]', draft?.issue && 'bg-muted/40')}>
                <div className="min-w-0">
                  <p className="font-medium">{column}</p>
                  <p className="truncate text-xs text-muted-foreground" title={String(row.values[i] ?? '')}>{t('datasets.annotation.api.table.now', { value: String(row.values[i] ?? '') })}</p>
                </div>
                <div className="space-y-1.5">
                  <select aria-label={t('datasets.annotation.api.table.problemWith', { column })} disabled={!open} value={draft?.issue ?? ''} onChange={(e) => patch(column, { issue: e.target.value })}
                    className="h-8 w-full rounded-md border bg-background px-2 text-sm" style={draft?.issue ? color(draft.issue) : undefined}>
                    <option value="">{t('datasets.annotation.api.table.noProblem')}</option>
                    {task.labels.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
                  </select>
                  {draft?.issue && (
                    <>
                      <Input className={cn('h-8 font-mono', mismatch && 'border-destructive')} aria-label={t('datasets.annotation.api.table.correctedOf', { column })} placeholder={reference?.formats[0] || t('datasets.annotation.api.table.corrected')}
                        disabled={!open} value={draft.corrected} onChange={(e) => patch(column, { corrected: e.target.value })} />
                      {mismatch && <p role="status" className="text-xs text-destructive">{t('datasets.annotation.formatMismatch', { format: reference!.formats.join(' | ') })}</p>}
                      <Input className="h-8" aria-label={t('datasets.annotation.api.table.reasonFor', { column })} placeholder={t('datasets.annotation.spanReason')} disabled={!open} value={draft.reason} onChange={(e) => patch(column, { reason: e.target.value })} />
                    </>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
        <ErrorNotice error={put.error ?? remove.error} />
        {put.data && put.data.cellWarnings.length > 0 && <p role="status" className="text-sm text-amber-700 dark:text-amber-400">{t('datasets.annotation.api.warned', { count: put.data.cellWarnings.length })}</p>}
        <DialogFooter>
          {row.mine && open && <Button variant="ghost" disabled={busy} onClick={() => remove.mutate({ split, rowIndex: row.rowIndex }, { onSuccess: onClose })}>{t('datasets.annotation.api.table.removeReview')}</Button>}
          <Button variant="ghost" onClick={onClose}>{t('datasets.annotation.cancel')}</Button>
          <Button disabled={!open || busy || flagged.length === 0} onClick={save}>{t('datasets.annotation.save')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
