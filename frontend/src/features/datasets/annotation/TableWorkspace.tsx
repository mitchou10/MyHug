import { ArrowDown, ArrowLeft, ArrowUp, ArrowUpDown } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { Container } from '@/components/Container'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { cn } from '@/lib/utils'
import { useSchema } from './api/columns'
import { useDeleteAnswer, useProgress, usePutAnswer, useTaskRows, type TableView } from './api/tasks'
import { ReviewControls, useReviewPrefs } from './ReviewControls'
import type { ApiRow, ApiTask } from './api/types'
import { CellReviewDialog } from './CellReviewDialog'
import { color } from './ui'
import { canDecide, ProposalButtons } from './ApiProposal'

/** The rows of a table are read by windows of this many. */
export const TABLE_PAGE = 50

/** What I say about one row, saved as soon as it is said: a label chosen, or a number given. */
function AnswerCell({ task, split, row, onReview }: { task: ApiTask; split: string; row: ApiRow; onReview: () => void }) {
  const { t } = useTranslation()
  const put = usePutAnswer(task.id)
  const remove = useDeleteAnswer(task.id)
  const open = task.canAnnotate && task.status === 'open'
  // A proposal of a model is what the field shows until I answer.
  const proposal = row.mine || !canDecide(task) ? null : row.proposal
  const shown = row.mine ?? proposal?.answer
  const [draft, setDraft] = useState<number | undefined>(shown?.value ?? undefined)
  const busy = put.isPending || remove.isPending

  if (task.type === 'row_label') {
    const choose = (id: string) =>
      id ? put.mutate({ split, rowIndex: row.rowIndex, labelId: id, reason: row.mine?.reason ?? null, proposalId: proposal?.id }) : remove.mutate({ split, rowIndex: row.rowIndex })
    return (
      <div className="flex flex-col gap-1">
        <div className="flex items-center gap-1">
          <select aria-label={t('datasets.annotation.api.table.labelOf', { n: row.rowIndex + 1 })} disabled={!open || busy} value={shown?.labelId ?? ''} onChange={(e) => choose(e.target.value)}
            className="h-8 rounded-md border bg-background px-2 text-sm" style={shown?.labelId ? color(shown.labelId) : undefined}>
            <option value="">{t('datasets.annotation.api.table.noLabel')}</option>
            {task.labels.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
          {proposal && <ProposalButtons task={task} proposal={proposal} row={row.rowIndex + 1} />}
        </div>
        <ErrorNotice error={put.error ?? remove.error} className="text-xs text-destructive" />
      </div>
    )
  }

  if (task.type === 'cell_review') {
    return (
      <div className="flex items-center gap-1">
        <Button size="sm" variant={shown ? 'default' : 'outline'} disabled={busy} aria-label={t('datasets.annotation.api.table.reviewOf', { n: row.rowIndex + 1 })} onClick={onReview}>
          {shown ? t('datasets.annotation.api.table.flaggedCount', { count: shown.cells.length }) : t('datasets.annotation.api.table.review')}
        </Button>
        {proposal && <ProposalButtons task={task} proposal={proposal} row={row.rowIndex + 1} />}
      </div>
    )
  }

  // A regression: the number is sent when the field is left or Enter is pressed, and taken back when it is emptied.
  const save = () => {
    if (!open || busy || draft === (shown?.value ?? undefined)) return
    if (draft === undefined) remove.mutate({ split, rowIndex: row.rowIndex })
    else put.mutate({ split, rowIndex: row.rowIndex, value: draft, proposalId: proposal?.id })
  }
  const scale = task.scale!
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center gap-1">
        <input type="number" disabled={!open || busy} aria-label={t('datasets.annotation.api.table.valueOf', { n: row.rowIndex + 1 })} min={scale.min} max={scale.max} step={scale.step}
          value={draft ?? ''} onChange={(e) => setDraft(e.target.value === '' ? undefined : Number(e.target.value))} onBlur={save} onKeyDown={(e) => { if (e.key === 'Enter') save() }}
          className="h-8 w-28 rounded-md border bg-background px-2 font-mono text-sm" />
        {scale.unit && <span className="text-xs text-muted-foreground">{scale.unit}</span>}
        {proposal && <ProposalButtons task={task} proposal={proposal} row={row.rowIndex + 1} />}
      </div>
      <ErrorNotice error={put.error ?? remove.error} className="text-xs text-destructive" />
    </div>
  )
}

/** Where one annotates a table of the API: its rows by windows, filtered and sorted, each answered in place. */
export function TableWorkspace({ owner, name, task }: { owner: string; name: string; task: ApiTask }) {
  const { t } = useTranslation()
  const [split, setSplit] = useState<string | null>(null)
  const [page, setPage] = useState(0)
  const [view, setView] = useState<TableView>({ filter: 'all', sort: null, descending: false })
  const [prefs, setPrefs] = useReviewPrefs(task.id)
  const rows = useTaskRows(task.id, split, page * TABLE_PAGE, { ...view, minConfidence: prefs.minConfidence }, TABLE_PAGE)
  const progress = useProgress(task.id)
  const reviewing = task.type === 'cell_review'
  const schema = useSchema(`${owner}/${name}`, reviewing)
  const [reviewed, setReviewed] = useState<number | null>(null)
  const data = rows.data
  const total = data?.total ?? 0
  const current = data?.split ?? split ?? ''
  const pages = Math.max(1, Math.ceil(total / TABLE_PAGE))
  const change = (next: Partial<TableView>) => { setView({ ...view, ...next }); setPage(0) }
  /** A click on a column sorts by it, a second one reverses, a third one stops sorting. */
  const sortBy = (column: string) => {
    if (view.sort !== column) change({ sort: column, descending: false })
    else if (!view.descending) change({ descending: true })
    else change({ sort: null, descending: false })
  }

  return (
    <Container className="max-w-6xl py-6">
      <Link to={`/datasets/${owner}/${name}`} className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" />{owner}/{name}</Link>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-semibold">{task.name}</h1>
        <Badge variant="secondary">{t(`datasets.annotation.tasks.${task.type}.title`)}</Badge>
        {task.status === 'closed' && <Badge variant="outline">{t('datasets.annotation.api.status.closed')}</Badge>}
        {task.scale && <span className="text-sm text-muted-foreground">{t('datasets.annotation.api.scaleOf', { min: task.scale.min, max: task.scale.max, unit: task.scale.unit ?? '' })}</span>}
        <span className="ml-auto text-sm text-muted-foreground">{t('datasets.annotation.progress', { done: progress.data?.mineSubmitted ?? 0, total: progress.data?.total ?? total })}</span>
      </div>
      {task.status === 'closed' && <p className="mt-2 text-sm text-muted-foreground">{t('datasets.annotation.api.statusHint.closed')}</p>}

      <ReviewControls task={task} prefs={prefs} withOrder={false} onChange={(next) => { setPrefs(next); setPage(0) }} />
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {data && data.splits.length > 1 && data.splits.map((s) => (
          <Button key={s} size="sm" variant={s === current ? 'default' : 'outline'} aria-pressed={s === current} onClick={() => { setSplit(s); setPage(0) }}>{s}</Button>
        ))}
        <div className="ml-auto flex items-center gap-1" role="group" aria-label={t('datasets.annotation.api.table.show')}>
          {(reviewing ? ['all', 'todo', 'flagged'] as const : ['all', 'todo', 'done'] as const).map((f) => (
            <Button key={f} size="sm" variant={view.filter === f ? 'default' : 'outline'} aria-pressed={view.filter === f} onClick={() => change({ filter: f })}>{t(`datasets.annotation.api.table.filter.${f}`)}</Button>
          ))}
        </div>
      </div>

      {rows.isError && <ErrorNotice error={rows.error} className="mt-4 text-sm text-destructive" />}
      {rows.isPending && <Skeleton className="mt-4 h-64 rounded-xl" />}
      {data && total === 0 && <p className="mt-6 rounded-lg border border-dashed py-10 text-center text-muted-foreground">{t(view.filter === 'all' ? 'datasets.annotation.api.noRows' : 'datasets.annotation.api.table.noneHere')}</p>}
      {data && total > 0 && (
        <div className="mt-4 overflow-x-auto rounded-xl border">
          <table className="w-full text-sm">
            <thead className="bg-muted/50 text-left">
              <tr>
                <th scope="col" className="px-3 py-2 font-medium text-muted-foreground">#</th>
                {data.columns.map((c) => (
                  <th key={c} scope="col" aria-sort={view.sort === c ? (view.descending ? 'descending' : 'ascending') : 'none'} className="px-3 py-2 font-medium">
                    <button type="button" className="inline-flex items-center gap-1 hover:text-primary" aria-label={t('datasets.annotation.api.table.sortBy', { column: c })} onClick={() => sortBy(c)}>
                      {c}
                      {view.sort === c ? (view.descending ? <ArrowDown className="size-3.5" /> : <ArrowUp className="size-3.5" />) : <ArrowUpDown className="size-3.5 opacity-40" />}
                    </button>
                  </th>
                ))}
                <th scope="col" className="px-3 py-2 font-medium">{t('datasets.annotation.api.table.answer')}</th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row) => (
                <tr key={`${current}:${row.rowIndex}`} className={cn('border-t align-top', row.mine?.status === 'submitted' && 'bg-primary/5')}>
                  <td className="px-3 py-2 text-xs text-muted-foreground">{row.rowIndex + 1}</td>
                  {row.values.map((v, i) => {
                    const flaggedCell = row.mine?.cells.find((c) => c.column === data.columns[i])
                    return (
                      <td key={i} className="max-w-xs truncate px-3 py-2" style={flaggedCell ? color(flaggedCell.issueLabelId) : undefined}
                        title={flaggedCell?.correctedValue ? `${String(v ?? '')} → ${flaggedCell.correctedValue}` : String(v ?? '')}>
                        {v === null || v === undefined ? '' : String(v)}
                      </td>
                    )
                  })}
                  <td className="px-3 py-2"><AnswerCell key={`${row.mine?.updatedAt ?? ''}:${row.mine?.value ?? ''}:${row.mine?.labelId ?? ''}:${row.proposal?.id ?? ''}`} task={task} split={current} row={row} onReview={() => setReviewed(row.rowIndex)} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && total > 0 && (
        <div className="mt-3 flex items-center gap-2 text-xs text-muted-foreground">
          <Button size="sm" variant="ghost" disabled={page <= 0} onClick={() => setPage(page - 1)}>{t('datasets.annotation.api.previous')}</Button>
          <span>{t('datasets.annotation.api.table.range', { from: page * TABLE_PAGE + 1, to: Math.min(total, (page + 1) * TABLE_PAGE), total })}</span>
          <Button size="sm" variant="ghost" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>{t('datasets.annotation.api.next')}</Button>
        </div>
      )}
      {reviewing && data && reviewed !== null && data.rows.find((r) => r.rowIndex === reviewed) && (
        <CellReviewDialog key={reviewed} task={task} split={current} row={data.rows.find((r) => r.rowIndex === reviewed)!} columns={data.columns} schema={schema.data?.columns ?? []} onClose={() => setReviewed(null)} />
      )}
    </Container>
  )
}

