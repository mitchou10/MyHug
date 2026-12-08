import { ArrowLeft } from 'lucide-react'
import { Fragment, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { Container } from '@/components/Container'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { ROWS_PER_PAGE, plainView, useProgress, useTaskRows } from './api/tasks'
import type { ApiRow, ApiTask } from './api/types'
import { ApiProposalBanner, canDecide } from './ApiProposal'
import { ReviewControls, useReviewPrefs } from './ReviewControls'

/** What the form of a row is given: where the row is, and how to go on to the next one. */
export interface RowFormProps { task: ApiTask; split: string; row: ApiRow; last: boolean; onNext: () => void }

/**
 * Where one annotates a task of the API: one row at a time, any row reachable, my progress. What is answered on a row
 * depends on the kind of task, so its form is given (`form`); it is made again for each row and each saved answer.
 */
export function TaskShell({ owner, name, task, form }: { owner: string; name: string; task: ApiTask; form: (props: RowFormProps) => ReactNode }) {
  const { t } = useTranslation()
  const [split, setSplit] = useState<string | null>(null)
  const [idx, setIdx] = useState(0)
  const [jump, setJump] = useState('')
  const offset = Math.floor(idx / ROWS_PER_PAGE) * ROWS_PER_PAGE
  const [prefs, setPrefs] = useReviewPrefs(task.id)
  const rows = useTaskRows(task.id, split, offset, { ...plainView, minConfidence: prefs.minConfidence, order: prefs.order })
  const progress = useProgress(task.id)
  const page = rows.data
  const total = page?.total ?? 0
  // A review by confidence lists the rows by their rank: the row shown is the one at this place, whatever its number.
  const row = prefs.order ? page?.rows[idx - offset] : page?.rows.find((r) => r.rowIndex === idx)
  const current = page?.split ?? split ?? ''
  const go = (i: number) => setIdx(Math.max(0, Math.min(Math.max(0, total - 1), i)))
  const choose = (s: string) => { setSplit(s); setIdx(0); setJump('') }

  return (
    <Container className="max-w-4xl py-6">
      <Link to={`/datasets/${owner}/${name}`} className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" />{owner}/{name}</Link>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-semibold">{task.name}</h1>
        <Badge variant="secondary">{t(`datasets.annotation.tasks.${task.type}.title`)}</Badge>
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
      <ReviewControls task={task} prefs={prefs} left={page?.left} onChange={(next) => { setPrefs(next); setIdx(0) }} />
      <div className="mt-2 flex items-center gap-2 text-xs text-muted-foreground">
        <Button size="sm" variant="ghost" disabled={idx <= 0} onClick={() => go(idx - 1)}>{t('datasets.annotation.api.previous')}</Button>
        <span>{total ? t('datasets.annotation.api.position', { n: idx + 1, total }) : ''}</span>
        <Button size="sm" variant="ghost" disabled={idx >= total - 1} onClick={() => go(idx + 1)}>{t('datasets.annotation.api.next')}</Button>
      </div>

      {rows.isError && <ErrorNotice error={rows.error} className="mt-4 text-sm text-destructive" />}
      {rows.isPending && <Skeleton className="mt-6 h-40 rounded-xl" />}
      {page && total === 0 && <p className="mt-6 rounded-lg border border-dashed py-10 text-center text-muted-foreground">{t('datasets.annotation.api.noRows')}</p>}
      {row && <Fragment key={`${current}:${row.rowIndex}:${row.mine?.updatedAt ?? ''}:${row.proposal?.id ?? ''}`}>
        {row.proposal && canDecide(task) && <ApiProposalBanner task={task} proposal={row.proposal} />}
        {form({ task, split: current, row, last: idx >= total - 1, onNext: () => go(idx + 1) })}
      </Fragment>}
    </Container>
  )
}
