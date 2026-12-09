import { Play } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { useDataset } from '@/features/datasets/api/datasets'
import { useAllowExternalPreannotators, useGiveTask, usePreannotators } from './api/preannotations'
import type { ApiParam, ApiPreannotator, ApiStats, ApiTask } from './api/types'

/** Where to learn how to write and start one. */
export const SDK_DOCS = 'https://github.com/mitchou10/MyHug/blob/main/sdk/README.md#writing-a-preannotator'

const address = (p: ApiPreannotator) => `${p.owner}/${p.name}`
const pct = (x: number) => `${Math.round(x * 100)} %`
export type Value = string | boolean

/** The values a form starts with: the defaults the preannotator declares. */
export const initial = (params: ApiParam[]): Record<string, Value> =>
  Object.fromEntries(params.map((p) => [p.name, p.type === 'boolean' ? p.default === true : p.default === null || p.default === undefined ? '' : String(p.default)]))

/** The parameters to send: what was left empty is left out (the server fills in the defaults). */
export function paramsOf(params: ApiParam[], values: Record<string, Value>): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const p of params) {
    const v = values[p.name]
    if (p.type === 'boolean') out[p.name] = v === true
    else if (v === '' || v === undefined) continue
    else out[p.name] = p.type === 'integer' || p.type === 'number' ? Number(v) : v
  }
  return out
}

export function ParamField({ param, value, onChange }: { param: ApiParam; value: Value; onChange: (v: Value) => void }) {
  const hint = [param.description, param.min !== null || param.max !== null ? `${param.min ?? '…'} – ${param.max ?? '…'}` : ''].filter(Boolean).join(' · ')
  return (
    <label className="space-y-1 text-xs">
      <span className="font-medium">{param.name}</span>
      {param.type === 'boolean' ? (
        <input className="ml-2 align-middle" type="checkbox" checked={value === true} onChange={(e) => onChange(e.target.checked)} />
      ) : param.type === 'choice' ? (
        <select className="block h-9 w-40 rounded-md border bg-background px-2 text-sm" value={String(value)} onChange={(e) => onChange(e.target.value)}>
          {param.default === null && <option value="" />}
          {param.choices.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      ) : (
        <Input
          className="h-9 w-40" value={String(value)} onChange={(e) => onChange(e.target.value)} maxLength={500}
          type={param.type === 'integer' || param.type === 'number' ? 'number' : 'text'}
          min={param.min ?? undefined} max={param.max ?? undefined} step={param.type === 'integer' ? 1 : 'any'}
        />
      )}
      {hint && <span className="block text-muted-foreground">{hint}</span>}
    </label>
  )
}

/** What people decided of the proposals of each version of this preannotator, from the statistics of the task. */
function Results({ p, stats }: { p: ApiPreannotator; stats: ApiStats | undefined }) {
  const { t } = useTranslation()
  const mine = (stats?.models ?? []).filter((m) => m.model === p.name)
  if (!mine.length) return <p className="text-xs text-muted-foreground">{t('datasets.annotation.pre.pick.noResults')}</p>
  return (
    <ul className="text-xs text-muted-foreground">
      {mine.map((m) => (
        <li key={m.version}>{t('datasets.annotation.pre.pick.results', { version: m.version || '—', n: m.decided, asIs: pct(m.acceptRate), edited: pct(m.editRate), rejected: pct(m.rejectRate) })}</li>
      ))}
    </ul>
  )
}

/** Chooses who makes the proposals of a task: a preannotator that is there takes the rows and sends them. */
export function PreannotatorPicker({ task, stats }: { task: ApiTask; stats: ApiStats | undefined }) {
  const { t } = useTranslation()
  const list = usePreannotators(task.dataset, task.type)
  const give = useGiveTask(task.id)
  const [owner, datasetName] = task.dataset.split('/')
  const dataset = useDataset(owner, datasetName)
  const allow = useAllowExternalPreannotators(task.dataset)
  // The rows go to the preannotators of the owner of the dataset; to the others only when the dataset says so.
  const allowed = dataset.data?.allowExternalPreannotators ?? false
  const refused = (p: ApiPreannotator) => p.owner.toLowerCase() !== owner.toLowerCase() && !allowed
  const usable = (p: ApiPreannotator) => p.online && !refused(p)
  const [chosen, setChosen] = useState('')
  const [values, setValues] = useState<Record<string, Value>>({})
  const [mode, setMode] = useState<'unannotated' | 'all' | 'sample'>('unannotated')
  const [size, setSize] = useState('')
  const preannotators = list.data ?? []
  const picked = preannotators.find((p) => address(p) === chosen && usable(p))
  const anyOnline = preannotators.some(usable)
  const ready = !!picked && (mode !== 'sample' || Number(size) >= 1) && !give.isPending

  const choose = (p: ApiPreannotator) => { setChosen(address(p)); setValues(initial(p.params)) }
  const launch = () => {
    if (!picked || !ready) return
    give.mutate({ preannotator: address(picked), params: paramsOf(picked.params, values), selection: { mode, ...(mode === 'sample' ? { size: Number(size) } : {}) } })
  }

  return (
    <section className="space-y-2" aria-label={t('datasets.annotation.pre.pick.title')}>
      <h3 className="text-sm font-medium">{t('datasets.annotation.pre.pick.title')}</h3>
      <ErrorNotice error={list.error} className="text-xs text-destructive" />
      {list.isSuccess && !anyOnline && (
        <p className="rounded-md border border-dashed p-2 text-xs text-muted-foreground">
          {preannotators.length ? t('datasets.annotation.pre.pick.noneUsable') : t('datasets.annotation.pre.pick.none', { type: task.type })}{' '}
          <a className="underline" href={SDK_DOCS} target="_blank" rel="noreferrer">{t('datasets.annotation.pre.pick.docs')}</a>
        </p>
      )}
      {dataset.isSuccess && (
        <label className="flex items-start gap-2 text-xs">
          <input type="checkbox" className="mt-0.5" checked={allowed} disabled={allow.isPending} onChange={(e) => allow.mutate(e.target.checked)} />
          <span><span className="font-medium">{t('datasets.annotation.pre.pick.allowExternal')}</span> <span className="text-muted-foreground">{t('datasets.annotation.pre.pick.allowExternalHint')}</span></span>
        </label>
      )}
      <ErrorNotice error={allow.error} className="text-xs text-destructive" />
      <ul className="space-y-1.5">
        {preannotators.map((p) => (
          <li key={address(p)}>
            <label className={cn('flex gap-2 rounded-lg border p-2 text-sm', usable(p) ? 'cursor-pointer' : 'opacity-60', address(p) === chosen && usable(p) && 'border-primary bg-primary/5')}>
              <input type="radio" name="preannotator" className="mt-1" disabled={!usable(p)} checked={address(p) === chosen && usable(p)} onChange={() => choose(p)} aria-label={address(p)} />
              <span className="min-w-0 flex-1 space-y-0.5">
                <span className="flex flex-wrap items-center gap-1.5">
                  <span className="font-medium">{address(p)}</span>
                  {p.version && <Badge variant="outline">{p.version}</Badge>}
                  <Badge variant={p.online ? 'default' : 'secondary'}>{t(p.online ? 'datasets.annotation.pre.pick.online' : 'datasets.annotation.pre.pick.offline')}</Badge>
                  {p.shared && <Badge variant="outline">{t('datasets.annotation.pre.pick.shared')}</Badge>}
                </span>
                {p.description && <span className="block text-xs text-muted-foreground">{p.description}</span>}
                <span className="block text-xs text-muted-foreground">
                  {t('datasets.annotation.pre.pick.can', { types: p.taskTypes.join(', '), batch: p.maxBatch })}
                  {p.languages.length > 0 && ` · ${p.languages.join(', ')}`}
                </span>
                {refused(p) && <span className="block text-xs text-destructive">{t('datasets.annotation.pre.pick.external', { owner })}</span>}
                <Results p={p} stats={stats} />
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
          <div className="flex flex-wrap items-end gap-3">
            <label className="space-y-1 text-xs">{t('datasets.annotation.pre.pick.rows')}
              <select className="block h-9 rounded-md border bg-background px-2 text-sm" value={mode} onChange={(e) => setMode(e.target.value as typeof mode)}>
                <option value="unannotated">{t('datasets.annotation.pre.pick.unannotated')}</option>
                <option value="all">{t('datasets.annotation.pre.pick.all')}</option>
                <option value="sample">{t('datasets.annotation.pre.pick.sample')}</option>
              </select>
            </label>
            {mode === 'sample' && (
              <label className="space-y-1 text-xs">{t('datasets.annotation.pre.pick.size')}
                <Input className="h-9 w-28" type="number" min={1} value={size} onChange={(e) => setSize(e.target.value)} />
              </label>
            )}
            <Button type="submit" disabled={!ready}><Play />{t('datasets.annotation.pre.pick.launch')}</Button>
          </div>
          <ErrorNotice error={give.error} className="text-xs text-destructive" />
        </form>
      )}
    </section>
  )
}
