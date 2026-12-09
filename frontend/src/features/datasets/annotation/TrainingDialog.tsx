import { CircleAlert, Play, Square } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { useDataset } from '@/features/datasets/api/datasets'
import { useGiveTask, useModelStats, usePreannotators } from './api/preannotations'
import { type ApiTrainer, type ApiTraining, type Holdout, useAllowExternalTrainers, usePlan, useStartTraining, useStopTraining, useTrainers, useTrainings } from './api/trainings'
import type { ApiTask } from './api/types'
import { initial, ParamField, paramsOf, type Value } from './PreannotatorPicker'
import { curveOf, fractionDone, polyline, trainingSecondsLeft } from './training'

/** Where to learn how to write and start a trainer. */
export const TRAINER_DOCS = 'https://github.com/mitchou10/MyHug/blob/main/sdk/README.md#writing-a-trainer'

const address = (p: ApiTrainer) => `${p.owner}/${p.name}`
const duration = (seconds: number) => (seconds < 90 ? `${seconds} s` : seconds < 5400 ? `${Math.round(seconds / 60)} min` : `${(seconds / 3600).toFixed(1)} h`)
const number = (n: number) => (Math.abs(n) >= 100 ? n.toFixed(0) : Math.abs(n) >= 1 ? n.toFixed(2) : n.toPrecision(3))

/** The curve of what the trainer reports (the loss by default): drawn from what it said, so it is declared too. */
function Curve({ job }: { job: ApiTraining }) {
  const { t } = useTranslation()
  const curve = curveOf(job)
  if (!curve) return null
  return (
    <figure className="space-y-0.5" data-testid="curve">
      <svg viewBox="0 0 240 60" className="h-16 w-full max-w-sm rounded-md border bg-muted/30" role="img" aria-label={t('datasets.annotation.train.job.curve', { name: curve.name })}>
        <polyline fill="none" stroke="currentColor" strokeWidth="1.5" className="text-primary" points={polyline(curve.values, 240, 60)} />
      </svg>
      <figcaption className="text-xs text-muted-foreground">{t('datasets.annotation.train.job.curve', { name: curve.name })} · {number(curve.values[0])} → {number(curve.values[curve.values.length - 1])}</figcaption>
    </figure>
  )
}

function JobCard({ task, job }: { task: ApiTask; job: ApiTraining }) {
  const { t } = useTranslation()
  const stop = useStopTraining(task.id)
  const going = job.status === 'queued' || job.status === 'running'
  const share = fractionDone(job)
  const left = trainingSecondsLeft(job, Date.now())
  const metrics = Object.entries(job.declaredMetrics)
  return (
    <div className="space-y-2 rounded-lg border p-3 text-sm" data-testid="training">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{job.trainer}</span>
        {job.trainerVersion && <Badge variant="outline">{job.trainerVersion}</Badge>}
        <Badge variant={going ? 'default' : job.status === 'failed' ? 'destructive' : 'secondary'}>{t(`datasets.annotation.train.status.${job.status}`)}</Badge>
        <span className="text-xs text-muted-foreground">{t('datasets.annotation.pre.api.by', { user: job.startedBy })}</span>
        {going && task.canEdit && <Button size="sm" variant="outline" className="ml-auto" disabled={stop.isPending} onClick={() => stop.mutate(job.id)}><Square />{t('datasets.annotation.train.job.stop')}</Button>}
      </div>
      <p className="text-xs text-muted-foreground">{t('datasets.annotation.train.job.rows', { train: job.trainRows, held: job.heldOutRows, version: job.datasetVersion ?? '—' })}</p>

      {going && (
        <div>
          <div className="h-2 overflow-hidden rounded-full bg-muted"><div className={cn('h-full', job.status === 'running' ? 'bg-primary' : 'bg-primary/40')} style={{ width: `${(share ?? 0) * 100}%` }} /></div>
          <p className="mt-1 text-xs text-muted-foreground">
            {job.status === 'queued' ? t('datasets.annotation.train.job.waiting') : job.step || t('datasets.annotation.train.job.noStep')}
            {share !== null && ` · ${Math.round(share * 100)} %`}
            {left !== null && ` · ${t('datasets.annotation.train.job.left', { time: duration(left) })}`}
          </p>
        </div>
      )}
      {going && job.trainerOnline === false && (
        <p className="flex items-center gap-1.5 text-xs text-destructive" role="alert"><CircleAlert className="size-3.5" />{t('datasets.annotation.train.job.gone', { name: job.trainer })}</p>
      )}
      {job.status === 'failed' && job.error && <p className="flex items-center gap-1.5 text-xs text-destructive" role="alert"><CircleAlert className="size-3.5" />{job.error}</p>}

      {(metrics.length > 0 || job.history.length > 1) && (
        <section className="space-y-1" aria-label={t('datasets.annotation.train.job.declared')}>
          <p className="flex items-center gap-1.5 text-xs font-medium">{t('datasets.annotation.train.job.declared')} <Badge variant="outline" title={t('datasets.annotation.train.job.declaredHint')}>{t('datasets.annotation.train.job.byTrainer')}</Badge></p>
          {metrics.length > 0 && <p className="flex flex-wrap gap-1.5 text-xs">{metrics.map(([k, v]) => <Badge key={k} variant="secondary">{k} {number(v)}</Badge>)}</p>}
          <Curve job={job} />
        </section>
      )}
      {job.logs.length > 0 && (
        <details className="text-xs">
          <summary className="cursor-pointer text-muted-foreground">{t('datasets.annotation.train.job.log', { n: job.logs.length })}</summary>
          <pre className="mt-1 max-h-40 overflow-auto rounded-md bg-muted p-2 font-mono">{job.logs.slice(-20).join('\n')}</pre>
        </details>
      )}

      {job.status === 'done' && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
          {job.version !== null
            ? <Link className="font-medium underline underline-offset-2" to={`/models/${job.model}?tab=versions`}>{t('datasets.annotation.train.job.version', { model: job.model, n: job.version })}</Link>
            : <span>{job.model}</span>}
          {job.evaluation
            ? <Link className="font-medium underline underline-offset-2" to={`/models/${job.model}?tab=eval`}>{t('datasets.annotation.train.job.evaluation')}</Link>
            : <span className="text-muted-foreground">{t('datasets.annotation.train.job.notScored')}</span>}
          {job.evaluation && <span className="text-muted-foreground">{t('datasets.annotation.train.job.scoredBy')}</span>}
        </div>
      )}
      {job.status === 'done' && job.version !== null && task.canEdit && <UseModel task={task} job={job} />}
      <ErrorNotice error={stop.error} className="text-xs text-destructive" />
    </div>
  )
}

/**
 * What a version that was trained can do for the rows nobody answered: the program that trained it serves it as a
 * preannotator under the same name. A person decides what is proposed; nothing counts before. What people decided of
 * its proposals is told next to its score on the rows held out.
 */
function UseModel({ task, job }: { task: ApiTask; job: ApiTraining }) {
  const { t } = useTranslation()
  const serving = usePreannotators(task.dataset, task.type)
  const give = useGiveTask(task.id)
  const stats = useModelStats(task.id)
  const [owner, name] = job.trainer.split('/')
  const server = serving.data?.find((p) => p.owner === owner && p.name === name)
  const decided = stats.data?.models.find((m) => m.model === job.model && m.version === String(job.version))
  return (
    <div className="space-y-1 border-t pt-2 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline" disabled={!server?.online || give.isPending || give.isSuccess}
          onClick={() => give.mutate({ preannotator: job.trainer, params: {}, selection: { mode: 'unannotated' }, trained: { model: job.model, version: job.version as number } })}>
          <Play />{t('datasets.annotation.train.use.button')}
        </Button>
        {!server?.online && <span className="text-muted-foreground">{t(server ? 'datasets.annotation.train.use.offline' : 'datasets.annotation.train.use.notServed', { name: job.trainer })}</span>}
        {give.isSuccess && <span className="text-muted-foreground">{t('datasets.annotation.train.use.started')}</span>}
      </div>
      {decided && (
        <p className="text-muted-foreground" data-testid="decided">
          {t('datasets.annotation.train.use.decided', { n: decided.decided, kept: Math.round(decided.acceptRate * 100), edited: Math.round(decided.editRate * 100), rejected: Math.round(decided.rejectRate * 100) })}
        </p>
      )}
      <ErrorNotice error={give.error} className="text-xs text-destructive" />
    </div>
  )
}

/** Enough rows were answered since the last training that asked for it: the same settings, scored on the same rows. */
function Retrain({ task, job }: { task: ApiTask; job: ApiTraining }) {
  const { t } = useTranslation()
  const start = useStartTraining(task.id)
  return (
    <div className="space-y-1 rounded-lg border border-primary/40 bg-primary/5 p-3 text-sm" data-testid="retrain">
      <p className="font-medium">{t('datasets.annotation.train.retrain.title', { n: job.newAnswers })}</p>
      <p className="text-xs text-muted-foreground">{t('datasets.annotation.train.retrain.hint', { trainer: job.trainer })}</p>
      <Button size="sm" disabled={start.isPending}
        onClick={() => start.mutate({ trainer: job.trainer, params: job.params, holdout: { sameAs: job.id }, model: job.model.split('/')[1], retrainAfter: job.retrainAfter ?? undefined })}>
        <Play />{t('datasets.annotation.train.retrain.button')}
      </Button>
      <ErrorNotice error={start.error} className="text-xs text-destructive" />
    </div>
  )
}

/** The way to hold rows out, as a person says it. */
type Way = 'default' | 'split' | 'fraction'

function Launch({ task }: { task: ApiTask }) {
  const { t } = useTranslation()
  const [owner, datasetName] = task.dataset.split('/')
  const dataset = useDataset(owner, datasetName)
  const trainers = useTrainers(task.dataset, task.type)
  const start = useStartTraining(task.id)
  const [chosen, setChosen] = useState('')
  const [values, setValues] = useState<Record<string, Value>>({})
  const [way, setWay] = useState<Way>('default')
  const [split, setSplit] = useState('')
  const [percent, setPercent] = useState('20')
  const [seed, setSeed] = useState('0')
  const [model, setModel] = useState('')
  const [retrain, setRetrain] = useState('')

  const allow = useAllowExternalTrainers(task.dataset)
  const allowed = dataset.data?.allowExternalTrainers ?? false
  const refused = (p: ApiTrainer) => p.owner.toLowerCase() !== owner.toLowerCase() && !allowed
  const usable = (p: ApiTrainer) => p.online && !refused(p)
  const list = trainers.data ?? []
  const picked = list.find((p) => address(p) === chosen && usable(p))
  const splits = (dataset.data?.files ?? []).flatMap((f) => (f.path.startsWith('data/') ? [f.path.slice(5)] : []))
  const holdout: Holdout = way === 'split' ? { split } : way === 'fraction' ? { fraction: Number(percent) / 100, seed: Number(seed) || 0 } : {}
  const valid = way === 'default' || (way === 'split' ? !!split : Number(percent) > 0 && Number(percent) <= 90)
  const plan = usePlan(task.id, holdout, !!picked && valid)
  const ready = !!picked && valid && !!plan.data && plan.data.problems.length === 0 && !start.isPending

  const launch = () => {
    if (!picked || !ready) return
    start.mutate({ trainer: address(picked), params: paramsOf(picked.params, values), holdout, model: model.trim() || undefined, retrainAfter: Number(retrain) > 0 ? Number(retrain) : undefined })
  }

  return (
    <section className="space-y-2" aria-label={t('datasets.annotation.train.pick.title')}>
      <h3 className="text-sm font-medium">{t('datasets.annotation.train.pick.title')}</h3>
      <ErrorNotice error={trainers.error} className="text-xs text-destructive" />
      {trainers.isSuccess && !list.some(usable) && (
        <p className="rounded-md border border-dashed p-2 text-xs text-muted-foreground">
          {list.length ? t('datasets.annotation.train.pick.noneUsable') : t('datasets.annotation.train.pick.none', { type: task.type })}{' '}
          <a className="underline" href={TRAINER_DOCS} target="_blank" rel="noreferrer">{t('datasets.annotation.train.pick.docs')}</a>
        </p>
      )}
      {dataset.isSuccess && (
        <label className="flex items-start gap-2 text-xs">
          <input type="checkbox" className="mt-0.5" checked={allowed} disabled={allow.isPending} onChange={(e) => allow.mutate(e.target.checked)} />
          <span><span className="font-medium">{t('datasets.annotation.train.pick.allowExternal')}</span> <span className="text-muted-foreground">{t('datasets.annotation.train.pick.allowExternalHint')}</span></span>
        </label>
      )}
      <ErrorNotice error={allow.error} className="text-xs text-destructive" />
      <ul className="space-y-1.5">
        {list.map((p) => (
          <li key={address(p)}>
            <label className={cn('flex gap-2 rounded-lg border p-2 text-sm', usable(p) ? 'cursor-pointer' : 'opacity-60', address(p) === chosen && usable(p) && 'border-primary bg-primary/5')}>
              <input type="radio" name="trainer" className="mt-1" disabled={!usable(p)} checked={address(p) === chosen && usable(p)} onChange={() => { setChosen(address(p)); setValues(initial(p.params)) }} aria-label={address(p)} />
              <span className="min-w-0 flex-1 space-y-0.5">
                <span className="flex flex-wrap items-center gap-1.5">
                  <span className="font-medium">{address(p)}</span>
                  {p.version && <Badge variant="outline">{p.version}</Badge>}
                  <Badge variant={p.online ? 'default' : 'secondary'}>{t(p.online ? 'datasets.annotation.pre.pick.online' : 'datasets.annotation.pre.pick.offline')}</Badge>
                  {p.shared && <Badge variant="outline">{t('datasets.annotation.pre.pick.shared')}</Badge>}
                </span>
                {p.description && <span className="block text-xs text-muted-foreground">{p.description}</span>}
                <span className="block text-xs text-muted-foreground">
                  {t(p.hardware.kind === 'gpu' ? 'datasets.annotation.train.pick.gpu' : 'datasets.annotation.train.pick.cpu', { n: p.hardware.gpus, gpuMemory: p.hardware.gpuMemoryGb ?? '?', memory: p.hardware.memoryGb ?? '?' })}
                  {' · '}{t('datasets.annotation.train.pick.jobs', { n: p.maxJobs })}
                  {p.maxRows !== null && ` · ${t('datasets.annotation.train.pick.maxRows', { n: p.maxRows })}`}
                </span>
                {refused(p) && <span className="block text-xs text-destructive">{t('datasets.annotation.train.pick.external', { owner })}</span>}
              </span>
            </label>
          </li>
        ))}
      </ul>

      {picked && (
        <form className="space-y-3 rounded-lg border p-3" onSubmit={(e) => { e.preventDefault(); launch() }}>
          {picked.params.length > 0 && (
            <fieldset className="flex flex-wrap gap-3">
              <legend className="mb-1 text-xs font-medium">{t('datasets.annotation.pre.pick.params')}</legend>
              {picked.params.map((param) => <ParamField key={param.name} param={param} value={values[param.name] ?? ''} onChange={(v) => setValues((x) => ({ ...x, [param.name]: v }))} />)}
            </fieldset>
          )}
          <fieldset className="flex flex-wrap items-end gap-3">
            <legend className="mb-1 text-xs font-medium">{t('datasets.annotation.train.data.title')}</legend>
            <label className="space-y-1 text-xs">{t('datasets.annotation.train.data.heldOut')}
              <select className="block h-9 rounded-md border bg-background px-2 text-sm" value={way} onChange={(e) => setWay(e.target.value as Way)}>
                <option value="default">{t('datasets.annotation.train.data.default')}</option>
                <option value="split">{t('datasets.annotation.train.data.split')}</option>
                <option value="fraction">{t('datasets.annotation.train.data.fraction')}</option>
              </select>
            </label>
            {way === 'split' && (
              <label className="space-y-1 text-xs">{t('datasets.annotation.train.data.splitName')}
                <select className="block h-9 rounded-md border bg-background px-2 text-sm" value={split} onChange={(e) => setSplit(e.target.value)}>
                  <option value="" />
                  {splits.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </label>
            )}
            {way === 'fraction' && (
              <>
                <label className="space-y-1 text-xs">{t('datasets.annotation.train.data.percent')}
                  <Input className="h-9 w-24" type="number" min={1} max={90} value={percent} onChange={(e) => setPercent(e.target.value)} />
                </label>
                <label className="space-y-1 text-xs">{t('datasets.annotation.train.data.seed')}
                  <Input className="h-9 w-24" type="number" min={0} value={seed} onChange={(e) => setSeed(e.target.value)} />
                </label>
              </>
            )}
          </fieldset>

          <div aria-live="polite" className="space-y-1 text-xs" data-testid="plan">
            {plan.isPending && valid && <p className="text-muted-foreground">{t('datasets.annotation.train.data.counting')}</p>}
            <ErrorNotice error={plan.error} className="text-xs text-destructive" />
            {plan.data && (
              <>
                <p className="font-medium">{t('datasets.annotation.train.data.counts', { train: plan.data.trainRows, held: plan.data.heldOutRows })}</p>
                {Object.keys(plan.data.labels).length > 0 && (
                  <p className="text-muted-foreground">{Object.entries(plan.data.labels).map(([k, n]) => `${k}: ${n}`).join(' · ')}</p>
                )}
                {plan.data.tooFew.length > 0 && <p className="text-destructive">{t('datasets.annotation.train.data.tooFew', { labels: plan.data.tooFew.join(', ') })}</p>}
                {plan.data.problems.map((problem) => <p key={problem} className="flex items-center gap-1.5 text-destructive" role="alert"><CircleAlert className="size-3.5" />{problem}</p>)}
                <p className="text-muted-foreground">{t('datasets.annotation.train.data.heldHint')}</p>
              </>
            )}
          </div>

          <div className="flex flex-wrap items-end gap-3">
            <label className="space-y-1 text-xs">{t('datasets.annotation.train.model.label')}
              <Input className="h-9 w-56" value={model} onChange={(e) => setModel(e.target.value)} placeholder={t('datasets.annotation.train.model.placeholder')} maxLength={100} pattern="[a-z0-9][a-z0-9._-]*" />
            </label>
            <label className="space-y-1 text-xs">{t('datasets.annotation.train.retrain.after')}
              <Input className="h-9 w-32" type="number" min={1} value={retrain} onChange={(e) => setRetrain(e.target.value)} />
            </label>
            <Button type="submit" disabled={!ready}><Play />{t('datasets.annotation.train.launch')}</Button>
          </div>
          <p className="text-xs text-muted-foreground">{t('datasets.annotation.train.model.hint')}</p>
          <ErrorNotice error={start.error} className="text-xs text-destructive" />
        </form>
      )}
    </section>
  )
}

/**
 * Trains a model on the answers of a task. The platform runs no training: a trainer that registered itself takes the
 * job. A person picks who trains, sees what will be learnt from and what is held out **before** launching, and follows the
 * job; what the trainer reports is marked as declared, and the score of the model is computed by the platform.
 */
export function TrainingDialog({ task, open, onOpenChange }: { task: ApiTask; open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation()
  const jobs = useTrainings(task.id, open)
  // The latest training that asked for it, if nothing newer is going on and enough was answered since.
  const latest = jobs.data?.[0]
  const due = latest?.status === 'done' && latest.retrainAfter !== null && (latest.newAnswers ?? 0) >= latest.retrainAfter ? latest : null
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t('datasets.annotation.train.title')} · {task.name}</DialogTitle>
          <DialogDescription>{t('datasets.annotation.train.hint')}</DialogDescription>
        </DialogHeader>
        <div className="max-h-[60vh] space-y-5 overflow-y-auto pr-1">
          {task.canEdit && due && <Retrain task={task} job={due} />}
          {task.canEdit && <Launch task={task} />}
          <section className="space-y-2">
            <ErrorNotice error={jobs.error} className="text-sm text-destructive" />
            {jobs.data?.length === 0 && <p className="text-sm text-muted-foreground">{t('datasets.annotation.train.none')}</p>}
            {jobs.data?.map((j) => <JobCard key={j.id} task={task} job={j} />)}
          </section>
        </div>
      </DialogContent>
    </Dialog>
  )
}
