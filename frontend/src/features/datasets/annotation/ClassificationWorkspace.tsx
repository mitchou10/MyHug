import { ArrowLeft, Check, SkipForward, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { Container } from '@/components/Container'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import { ROWS_PER_PAGE, useDeleteAnswer, useProgress, usePutAnswer, useTaskRows } from './api/tasks'
import type { ApiRow, ApiTask } from './api/types'
import { color } from './ui'

/** The form of one row. It is made again for each row (see `key`), so it starts from my answer without any effect to copy it. */
function RowForm({ task, split, row, last, onNext }: { task: ApiTask; split: string; row: ApiRow; last: boolean; onNext: () => void }) {
  const { t } = useTranslation()
  const [labelId, setLabelId] = useState<string | null>(row.mine?.labelId ?? null)
  const [reason, setReason] = useState(row.mine?.reason ?? '')
  const put = usePutAnswer(task.id)
  const remove = useDeleteAnswer(task.id)
  const open = task.canAnnotate && task.status === 'open'
  const busy = put.isPending || remove.isPending

  const submit = () => {
    if (!open || !labelId || busy) return
    put.mutate({ split, rowIndex: row.rowIndex, labelId, reason: reason.trim() || null }, { onSuccess: () => { if (!last) onNext() } })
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

/** Where one annotates a task of the API: one row at a time, any row reachable, my progress, my answer saved and removed. */
export function ClassificationWorkspace({ owner, name, task }: { owner: string; name: string; task: ApiTask }) {
  const { t } = useTranslation()
  const [split, setSplit] = useState<string | null>(null)
  const [idx, setIdx] = useState(0)
  const [jump, setJump] = useState('')
  const offset = Math.floor(idx / ROWS_PER_PAGE) * ROWS_PER_PAGE
  const rows = useTaskRows(task.id, split, offset)
  const progress = useProgress(task.id)
  const page = rows.data
  const total = page?.total ?? 0
  const row = page?.rows.find((r) => r.rowIndex === idx)
  const current = page?.split ?? split ?? ''
  const go = (i: number) => setIdx(Math.max(0, Math.min(Math.max(0, total - 1), i)))
  const choose = (s: string) => { setSplit(s); setIdx(0); setJump('') }

  return (
    <Container className="max-w-4xl py-6">
      <Link to={`/datasets/${owner}/${name}`} className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" />{owner}/{name}</Link>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-semibold">{task.name}</h1>
        <Badge variant="secondary">{t('datasets.annotation.tasks.classification.title')}</Badge>
        {task.status === 'closed' && <Badge variant="outline">{t('datasets.annotation.api.status.closed')}</Badge>}
        <span className="ml-auto text-sm text-muted-foreground">{t('datasets.annotation.progress', { done: progress.data?.mineSubmitted ?? 0, total: progress.data?.total ?? total })}</span>
      </div>
      {task.status === 'closed' && <p className="mt-2 text-sm text-muted-foreground">{t('datasets.annotation.api.statusHint.closed')}</p>}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        {page && page.splits.length > 1 && page.splits.map((s) => (
          <Button key={s} size="sm" variant={s === current ? 'default' : 'outline'} aria-pressed={s === current} onClick={() => choose(s)}>{s}</Button>
        ))}
        <form className="ml-auto flex items-center gap-1" onSubmit={(e) => { e.preventDefault(); const n = Number(jump); if (Number.isInteger(n) && n >= 1) go(n - 1) }}>
          <Input className="h-8 w-24" type="number" min={1} max={Math.max(1, total)} aria-label={t('datasets.annotation.api.jump')} placeholder={t('datasets.annotation.api.jump')} value={jump} onChange={(e) => setJump(e.target.value)} />
          <Button type="submit" size="sm" variant="outline" disabled={!jump}>{t('datasets.annotation.api.go')}</Button>
        </form>
      </div>
      <div className="mt-2 flex items-center gap-2 text-xs text-muted-foreground">
        <Button size="sm" variant="ghost" disabled={idx <= 0} onClick={() => go(idx - 1)}>{t('datasets.annotation.api.previous')}</Button>
        <span>{total ? t('datasets.annotation.api.position', { n: idx + 1, total }) : ''}</span>
        <Button size="sm" variant="ghost" disabled={idx >= total - 1} onClick={() => go(idx + 1)}>{t('datasets.annotation.api.next')}</Button>
      </div>

      {rows.isError && <ErrorNotice error={rows.error} className="mt-4 text-sm text-destructive" />}
      {rows.isPending && <Skeleton className="mt-6 h-40 rounded-xl" />}
      {page && total === 0 && <p className="mt-6 rounded-lg border border-dashed py-10 text-center text-muted-foreground">{t('datasets.annotation.api.noRows')}</p>}
      {row && <RowForm key={`${current}:${row.rowIndex}:${row.mine?.updatedAt ?? ''}`} task={task} split={current} row={row} last={idx >= total - 1} onNext={() => go(idx + 1)} />}
    </Container>
  )
}
