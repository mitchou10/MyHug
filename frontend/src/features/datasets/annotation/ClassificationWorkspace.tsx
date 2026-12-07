import { Check, SkipForward, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import { useDeleteAnswer, usePutAnswer } from './api/tasks'
import { TaskShell, type RowFormProps } from './TaskShell'
import type { ApiTask } from './api/types'
import { color } from './ui'

/** The form of one row. It is made again for each row (see `key`), so it starts from my answer without any effect to copy it. */
function RowForm({ task, split, row, last, onNext }: RowFormProps) {
  const { t } = useTranslation()
  // A proposal of a model is where the form starts, until I answer.
  const start = row.mine ?? row.proposal?.answer
  const [labelId, setLabelId] = useState<string | null>(start?.labelId ?? null)
  const [reason, setReason] = useState(start?.reason ?? '')
  const put = usePutAnswer(task.id)
  const remove = useDeleteAnswer(task.id)
  const open = task.canAnnotate && task.status === 'open'
  const busy = put.isPending || remove.isPending

  const submit = () => {
    if (!open || !labelId || busy) return
    put.mutate({ split, rowIndex: row.rowIndex, labelId, reason: reason.trim() || null, proposalId: row.proposal?.id }, { onSuccess: () => { if (!last) onNext() } })
  }

  // Keys 1, 2, 3… choose a label, Enter sends the answer: not while typing in a field.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest('textarea,input')) return
      const n = Number(e.key)
      if (open && n >= 1 && n <= task.labels.length) setLabelId(task.labels[n - 1].id)
      else if (e.key === 'Enter') submit()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  return (
    <>
      <div className="mt-6 rounded-xl border p-6">
        <div className="mb-3 flex items-center gap-2 text-xs text-muted-foreground">
          <span>{t('datasets.annotation.row', { n: row.rowIndex })}</span>
          {row.mine && <Badge variant="outline">{t('datasets.annotation.api.answered')}</Badge>}
        </div>
        <p className="text-lg leading-relaxed whitespace-pre-wrap">{row.text}</p>
      </div>

      <div className="mt-4 space-y-2">
        <div className="grid gap-2 sm:grid-cols-2" role="group" aria-label={t('datasets.annotation.api.labels')}>
          {task.labels.map((l, i) => (
            <Button key={l.id} variant="outline" disabled={!open} aria-pressed={labelId === l.id} title={l.description} onClick={() => setLabelId(l.id)}
              className={cn('h-auto justify-start gap-2 py-2 text-left whitespace-normal', labelId === l.id && 'ring-2 ring-primary')} style={labelId === l.id ? color(l.id) : undefined}>
              <kbd className="rounded bg-background/70 px-1.5 text-xs">{i + 1}</kbd>
              <span className="flex flex-col gap-0.5">
                <span>{l.name}</span>
                {l.description && <span className="text-xs font-normal opacity-80">{l.description}</span>}
              </span>
            </Button>
          ))}
        </div>
        <div className="space-y-1.5 pt-2">
          <label htmlFor="reason" className="text-sm font-medium">{t('datasets.annotation.reason')} <span className="font-normal text-muted-foreground">({t('datasets.annotation.optional')})</span></label>
          <Textarea id="reason" rows={2} disabled={!open} placeholder={t('datasets.annotation.reasonPlaceholder')} value={reason} onChange={(e) => setReason(e.target.value)} />
        </div>
      </div>

      <ErrorNotice error={put.error ?? remove.error} className="mt-3 text-sm text-destructive" />
      <div className="mt-6 flex items-center justify-between gap-2">
        <div className="flex gap-1">
          <Button variant="ghost" disabled={last} onClick={onNext}><SkipForward />{t('datasets.annotation.skip')}</Button>
          {row.mine && open && <Button variant="ghost" disabled={busy} onClick={() => remove.mutate({ split, rowIndex: row.rowIndex }, { onSuccess: () => { setLabelId(null); setReason('') } })}><Trash2 />{t('datasets.annotation.api.remove')}</Button>}
        </div>
        <Button disabled={!open || !labelId || busy} onClick={submit}><Check />{t('datasets.annotation.submit')} <kbd className="rounded bg-primary-foreground/20 px-1.5 text-xs">↵</kbd></Button>
      </div>
    </>
  )
}

/** Where one classifies the texts of a task of the API: one label per row. */
export function ClassificationWorkspace({ owner, name, task }: { owner: string; name: string; task: ApiTask }) {
  return <TaskShell owner={owner} name={name} task={task} form={(props) => <RowForm {...props} />} />
}
