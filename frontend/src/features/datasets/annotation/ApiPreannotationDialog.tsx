import { CircleAlert, CircleCheck, Play, Square, Trash2 } from 'lucide-react'
import type { TFunction } from 'i18next'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { useDeleteRun, useFailures, useModelStats, useMoveRun, useRuns, useStartRun } from './api/preannotations'
import type { ApiRun, ApiTask } from './api/types'
import { PreannotatorPicker } from './PreannotatorPicker'
import { queueProgress, secondsLeft } from './queueProgress'

/** Decisions needed before a version of a model is put in front of the others. */
export const MIN_DECISIONS = 10
const pct = (x: number) => `${Math.round(x * 100)} %`

/** What to run, to send the proposals of a model to an open run (the platform runs no model). */
const snippet = (task: ApiTask, run: ApiRun) =>
  `from myhug import MyHug\n\ntask = MyHug().tasks.get("${task.id}")\nrun = task.run("${run.id}")\nrun.send_proposals(proposals)  # [{"split": "train", "row_index": 0, "label": "...", "confidence": 0.9}, ...]`

const duration = (seconds: number, t: TFunction) =>
  seconds < 90 ? t('datasets.annotation.pre.queue.seconds', { n: seconds }) : seconds < 5400 ? t('datasets.annotation.pre.queue.minutes', { n: Math.round(seconds / 60) }) : t('datasets.annotation.pre.queue.hours', { n: Math.round(seconds / 3600) })

/** The rows a preannotator could not do, and why. Read only when the list is opened. */
function Failures({ run }: { run: ApiRun }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const failures = useFailures(run.id, open)
  return (
    <details className="text-xs" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="cursor-pointer text-muted-foreground">{t('datasets.annotation.pre.queue.failedRows', { n: run.queue?.failed ?? 0 })}</summary>
      <ErrorNotice error={failures.error} className="text-xs text-destructive" />
      <ul className="mt-1 space-y-0.5">
        {failures.data?.map((f) => <li key={`${f.split}:${f.rowIndex}`}><span className="font-mono">{f.split}:{f.rowIndex}</span> — {f.message}</li>)}
      </ul>
    </details>
  )
}

function RunCard({ task, run, onDelete }: { task: ApiTask; run: ApiRun; onDelete: (id: string) => void }) {
  const { t } = useTranslation()
  const move = useMoveRun(task.id)
  const [confirming, setConfirming] = useState(false)
  // The proposals still shown that nobody decided on (a decision is counted once per person: this is exact for one annotator).
  const pending = Math.max(0, run.active - run.accepted - run.edited - run.rejected)
  const queue = queueProgress(run)
  const left = secondsLeft(run, Date.now())
  const waiting = run.preannotatorOnline === false && (run.status === 'running' || run.status === 'queued')
  const share = queue ? queue.share : run.expected ? Math.min(100, (run.proposals / run.expected) * 100) : run.status === 'done' ? 100 : 0
  const going = run.status === 'running' || run.status === 'queued'
  return (
    <div className="space-y-2 rounded-lg border p-3 text-sm" data-testid="run">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{run.preannotator ?? run.model}</span>
        {run.version && <Badge variant="outline">{run.version}</Badge>}
        <Badge variant={going ? 'default' : run.status === 'failed' ? 'destructive' : 'secondary'}>{t(`datasets.annotation.pre.status.${run.status}`)}</Badge>
        <span className="text-xs text-muted-foreground">{t('datasets.annotation.pre.api.by', { user: run.startedByUsername })}</span>
        {run.canEdit && (
          <div className="ml-auto flex gap-1.5">
            {going && <Button size="sm" variant="outline" disabled={move.isPending} onClick={() => move.mutate({ id: run.id, status: 'stopped' })}><Square />{t('datasets.annotation.pre.dialog.stop')}</Button>}
            {run.status === 'running' && !queue && <Button size="sm" variant="outline" disabled={move.isPending} onClick={() => move.mutate({ id: run.id, status: 'done' })}><CircleCheck />{t('datasets.annotation.pre.api.finish')}</Button>}
            {(queue ? run.status === 'stopped' : !going) && <Button size="sm" variant="outline" disabled={move.isPending} onClick={() => move.mutate({ id: run.id, status: 'running' })}><Play />{t('datasets.annotation.pre.dialog.resume')}</Button>}
            {confirming
              ? <Button size="sm" variant="destructive" onClick={() => { onDelete(run.id); setConfirming(false) }}>{t('datasets.annotation.pre.dialog.confirmDelete')}</Button>
              : <Button size="sm" variant="ghost" onClick={() => setConfirming(true)} onBlur={() => setConfirming(false)}><Trash2 />{t('datasets.annotation.pre.dialog.delete')}</Button>}
          </div>
        )}
      </div>
      <div>
        <div className="h-2 overflow-hidden rounded-full bg-muted"><div className={cn('h-full', run.status === 'running' ? 'bg-primary' : 'bg-primary/60')} style={{ width: `${share}%` }} /></div>
        <p className="mt-1 text-xs text-muted-foreground">
          {queue
            ? <>{t('datasets.annotation.pre.queue.progress', { done: queue.finished, total: queue.total })}{left !== null && ` · ${t('datasets.annotation.pre.queue.left', { time: duration(left, t) })}`}</>
            : run.expected ? t('datasets.annotation.pre.api.received', { n: run.proposals, total: run.expected }) : t('datasets.annotation.pre.api.receivedOnly', { n: run.proposals })}
        </p>
      </div>
      {waiting && <p className="flex items-center gap-1.5 text-xs text-destructive" role="alert"><CircleAlert className="size-3.5" />{t('datasets.annotation.pre.queue.waiting', { name: run.preannotator })}</p>}
      {run.status === 'failed' && run.error && <p className="flex items-center gap-1.5 text-xs text-destructive" role="alert"><CircleAlert className="size-3.5" />{run.error}</p>}
      {run.canEdit && !!run.queue?.failed && <Failures run={run} />}
      <div className="flex flex-wrap items-center gap-1.5 text-xs">
        <Badge variant="outline">{t('datasets.annotation.pre.counts.pending', { n: pending })}</Badge>
        <Badge variant="outline">{t('datasets.annotation.pre.counts.accepted', { n: run.accepted })}</Badge>
        <Badge variant="outline">{t('datasets.annotation.pre.counts.edited', { n: run.edited })}</Badge>
        <Badge variant="outline">{t('datasets.annotation.pre.counts.rejected', { n: run.rejected })}</Badge>
        {run.active > 0 && <Button size="sm" className="ml-auto" render={<Link to={`/datasets/${task.dataset}/annotate/${task.id}`} />}>{t('datasets.annotation.pre.dialog.validate')}</Button>}
      </div>
      {run.canEdit && run.status === 'running' && !queue && (
        <details className="text-xs">
          <summary className="cursor-pointer text-muted-foreground">{t('datasets.annotation.pre.api.howToSend')}</summary>
          <pre className="mt-1 overflow-x-auto rounded-md bg-muted p-2 font-mono">{snippet(task, run)}</pre>
        </details>
      )}
      <ErrorNotice error={move.error} className="text-xs text-destructive" />
    </div>
  )
}

/**
 * The runs of a task of the API and what people decided of their proposals. The platform runs no model: whoever can edit
 * the task opens a run for a model and a version, a script sends the proposals (see the SDK), and the people who annotate
 * decide. The statistics tell which version to trust, and stay when a run is deleted.
 */
export function ApiPreannotationDialog({ task, open, onOpenChange }: { task: ApiTask; open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation()
  const runs = useRuns(task.id, open)
  const stats = useModelStats(task.id, open)
  const start = useStartRun(task.id)
  const remove = useDeleteRun(task.id)
  const [model, setModel] = useState('')
  const [version, setVersion] = useState('')
  const [expected, setExpected] = useState('')
  const enough = (stats.data?.models ?? []).filter((m) => m.decided >= MIN_DECISIONS).sort((a, b) => b.score - a.score)

  const launch = () => {
    if (!model.trim() || start.isPending) return
    start.mutate({ model: model.trim(), version: version.trim(), expected: Number(expected) > 0 ? Number(expected) : undefined }, { onSuccess: () => { setModel(''); setVersion(''); setExpected('') } })
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t('datasets.annotation.pre.dialog.title')} · {task.name}</DialogTitle>
          <DialogDescription>{t('datasets.annotation.pre.dialog.hint')}</DialogDescription>
        </DialogHeader>
        <div className="max-h-[60vh] space-y-5 overflow-y-auto pr-1">
          {task.canEdit && <PreannotatorPicker task={task} stats={stats.data} />}
          {task.canEdit && (
            <section className="space-y-2">
              <h3 className="text-sm font-medium">{t('datasets.annotation.pre.dialog.start')}</h3>
              <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); launch() }}>
                <label className="space-y-1 text-xs">{t('datasets.annotation.pre.dialog.model')}
                  <Input className="h-9 w-48" value={model} onChange={(e) => setModel(e.target.value)} placeholder="acme/sentiment" maxLength={255} />
                </label>
                <label className="space-y-1 text-xs">{t('datasets.annotation.pre.api.version')}
                  <Input className="h-9 w-28" value={version} onChange={(e) => setVersion(e.target.value)} placeholder="v1" maxLength={100} />
                </label>
                <label className="space-y-1 text-xs">{t('datasets.annotation.pre.api.expected')}
                  <Input className="h-9 w-28" type="number" min={1} value={expected} onChange={(e) => setExpected(e.target.value)} />
                </label>
                <Button type="submit" disabled={!model.trim() || start.isPending}><Play />{t('datasets.annotation.pre.api.open')}</Button>
              </form>
              <p className="text-xs text-muted-foreground">{t('datasets.annotation.pre.api.openHint')}</p>
              <ErrorNotice error={start.error} className="text-xs text-destructive" />
            </section>
          )}

          <section className="space-y-2">
            <ErrorNotice error={runs.error} className="text-sm text-destructive" />
            {runs.data?.length === 0 && <p className="text-sm text-muted-foreground">{t('datasets.annotation.pre.dialog.none')}</p>}
            {runs.data?.map((r) => <RunCard key={r.id} task={task} run={r} onDelete={(id) => remove.mutate(id)} />)}
            {!!runs.data?.length && <p className="text-xs text-muted-foreground">{t('datasets.annotation.pre.dialog.deleteHint')}</p>}
            <ErrorNotice error={remove.error} className="text-xs text-destructive" />
          </section>

          <section className="space-y-2">
            <h3 className="text-sm font-medium">{t('datasets.annotation.pre.compare.title')}</h3>
            <ErrorNotice error={stats.error} className="text-sm text-destructive" />
            {stats.data && !stats.data.models.length && <p className="text-sm text-muted-foreground">{t('datasets.annotation.pre.compare.empty')}</p>}
            {!!stats.data?.models.length && (
              <>
                <div className="overflow-x-auto rounded-lg border">
                  <table className="w-full text-xs">
                    <thead className="bg-muted/50 text-left">
                      <tr>{(['model', 'decided', 'asIs', 'edited', 'rejected', 'effort', 'score'] as const).map((k) => <th key={k} className="px-2 py-1.5 font-medium">{t(`datasets.annotation.pre.compare.cols.${k}`)}</th>)}</tr>
                    </thead>
                    <tbody>
                      {stats.data.models.map((m) => (
                        <tr key={`${m.model}@${m.version}`} className={cn('border-t', enough[0] === m && 'bg-primary/5 font-medium')}>
                          <td className="px-2 py-1.5">{m.model}{m.version && <span className="text-muted-foreground"> {m.version}</span>}</td>
                          <td className="px-2 py-1.5">{m.decided}</td>
                          <td className="px-2 py-1.5">{pct(m.acceptRate)}</td>
                          <td className="px-2 py-1.5">{pct(m.editRate)}</td>
                          <td className="px-2 py-1.5">{pct(m.rejectRate)}</td>
                          <td className="px-2 py-1.5">{m.meanEditScore === null ? '—' : pct(m.meanEditScore)}</td>
                          <td className="px-2 py-1.5">{pct(m.score)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {stats.data.models.some((m) => m.bands.length > 0) && (
                  <div className="space-y-1" aria-label={t('datasets.annotation.pre.compare.bands.title')}>
                    <h4 className="text-xs font-medium">{t('datasets.annotation.pre.compare.bands.title')}</h4>
                    <ul className="space-y-0.5 text-xs text-muted-foreground">
                      {stats.data.models.filter((m) => m.bands.length > 0).flatMap((m) => m.bands.map((b) => (
                        <li key={`${m.model}@${m.version}:${b.low}`}>{t('datasets.annotation.pre.compare.bands.row', { model: `${m.model} ${m.version}`.trim(), from: Math.round(b.low * 100), to: Math.round(b.high * 100), decided: b.decided, rate: Math.round(b.acceptRate * 100) })}</li>
                      )))}
                    </ul>
                    <p className="text-xs text-muted-foreground">{t('datasets.annotation.pre.compare.bands.hint')}</p>
                  </div>
                )}
                <p className="text-xs text-muted-foreground">
                  {enough.length > 1 || (enough.length === 1 && stats.data.models.length === 1)
                    ? t('datasets.annotation.pre.compare.best', { model: `${enough[0].model} ${enough[0].version}`.trim(), score: Math.round(enough[0].score * 100) })
                    : t('datasets.annotation.pre.compare.notEnough', { n: MIN_DECISIONS })}
                </p>
                <p className="text-xs text-muted-foreground">{t('datasets.annotation.pre.compare.how')} {t('datasets.annotation.pre.api.effortHint')}</p>
                {stats.data.mineOnly && <p className="text-xs text-muted-foreground">{t('datasets.annotation.pre.api.mineOnly')}</p>}
              </>
            )}
          </section>
        </div>
      </DialogContent>
    </Dialog>
  )
}
