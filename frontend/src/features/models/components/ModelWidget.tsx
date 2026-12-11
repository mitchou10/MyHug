import { Play } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Input } from '@/components/ui/input'
import { useTry } from '../api/serving'
import { useVersions } from '../api/versions'
import type { Contract, ContractField, Model, Serving } from '../types'

const SAMPLE_TEXT = 'Un film magnifique, je recommande vivement ce chef-d’œuvre !'

/** What the relay says when it cannot give an answer, in a sentence for the page (the key of `models.widget.errors`). */
export function predictProblem(error: unknown): string {
  if (!(error instanceof ApiError)) return 'network'
  const known: Record<number, string> = { 409: 'notServed', 413: 'tooLarge', 422: 'rejected', 429: 'tooMany', 502: 'badAnswer', 503: 'down', 504: 'slow' }
  return known[error.status] ?? 'failed'
}

interface Scored { label: string; score: number }

const isScored = (x: unknown): x is Scored => !!x && typeof x === 'object' && typeof (x as Scored).label === 'string' && typeof (x as Scored).score === 'number'

/** The address of a medium a model made: a web address, or the file itself written in the answer (`data:image/png;base64,…`). Nothing else is opened. */
function mediaAddress(kind: 'image' | 'audio' | 'video', value: string): string | null {
  if (/^https?:\/\//i.test(value) || value.startsWith(`data:${kind}/`)) return value
  return null
}

/** What came back, shown as what the model declared it gives: bars for labels, a sentence for a text, JSON otherwise. */
export function Output({ output, kind }: { output: unknown; kind: Serving['output'] }) {
  const medium = typeof output === 'string' && (kind === 'image' || kind === 'audio' || kind === 'video') ? mediaAddress(kind, output) : null
  if (medium && kind === 'image') return <img src={medium} alt="" className="max-h-96 rounded-md border" />
  if (medium && kind === 'audio') return <audio src={medium} controls className="w-full" />
  if (medium && kind === 'video') return <video src={medium} controls className="max-h-96 rounded-md border" />
  if (typeof output === 'string' && kind !== 'text') return <p className="text-sm font-medium whitespace-pre-wrap">{output}</p>
  if (kind === 'labels' && Array.isArray(output) && output.length && output.every(isScored)) {
    const items = [...output].sort((a, b) => b.score - a.score)
    return (
      <div className="space-y-1.5">
        {items.map((s) => (
          <div key={s.label} className="flex items-center gap-2 text-sm">
            <span className="w-24 truncate">{s.label}</span>
            <div className="h-2 flex-1 overflow-hidden rounded-full bg-muted"><div className="h-full bg-primary" style={{ width: `${Math.min(1, Math.max(0, s.score)) * 100}%` }} /></div>
            <span className="w-12 text-right font-mono text-xs">{Math.round(s.score * 100)} %</span>
          </div>
        ))}
      </div>
    )
  }
  if (kind === 'text' && typeof output === 'string') return <p className="text-sm whitespace-pre-wrap">{output}</p>
  if (kind === 'values' && typeof output === 'number') return <p className="font-mono text-2xl">{output}</p>
  return <pre className="overflow-x-auto rounded bg-muted p-2 text-xs">{JSON.stringify(output, null, 2)}</pre>
}

type Param = Contract['params'][number]

/** What is typed for a field, as the contract wants it: a text, a number, a JSON value (a series, rows), or the address of a file. */
function valueOf(field: ContractField, typed: string): unknown {
  if (field.kind === 'number') {
    const n = Number(typed)
    if (!typed.trim() || Number.isNaN(n)) throw new Error(field.name)
    return n
  }
  if (field.kind === 'series' || field.kind === 'table') {
    try { return JSON.parse(typed) } catch { throw new Error(field.name) }
  }
  return typed
}

function paramsOf(params: Param[], typed: Record<string, string>): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const p of params) {
    const v = typed[p.name]
    if (v === undefined || v === '') continue
    out[p.name] = p.type === 'integer' || p.type === 'number' ? Number(v) : p.type === 'boolean' ? v === 'true' : v
  }
  return out
}

/** "Try it": give an input to a model and see what it answers. The platform relays it: nothing runs here. A model that a program serves is called through a queue: the call waits for the program, then the answer says which version gave it. */
export function ModelWidget({ model, serving }: { model: Model; serving: Serving | null }) {
  const { t } = useTranslation()
  const attempt = useTry(model.owner, model.name)
  const versions = useVersions(model.owner, model.name)
  const queue = model.online
  const offline = model.hasRuntimes && !model.online && !serving
  const served = model.servedVersions
  const [chosen, setChosen] = useState<number | null>(null)
  const version = chosen ?? (queue ? Math.max(...served, 0) || model.version : model.version)
  const contract = queue ? versions.data?.find((v) => v.number === version)?.contract ?? null : null
  const fields = contract?.input ?? []
  const byContract = fields.length > 0

  const [text, setText] = useState(serving?.input === 'text' ? SAMPLE_TEXT : '')
  const [typed, setTyped] = useState<Record<string, string>>({})
  const [set, setParams] = useState<Record<string, string>>({})
  const [broken, setBroken] = useState<string | null>(null)

  const asText = serving?.input === 'text'
  const change = () => { attempt.reset(); setBroken(null) }
  // What the model takes is described by the contract of the version, or is a text, or whatever the editor documented (a JSON value): a file is not sent from here.
  const run = () => {
    setBroken(null)
    const sent = chosen ?? undefined
    if (byContract) {
      try {
        const input = Object.fromEntries(fields.map((f) => [f.name, valueOf(f, typed[f.name] ?? '')]))
        return attempt.start({ input, params: paramsOf(contract!.params, set), version: sent ?? version })
      } catch (error) {
        return setBroken(t('models.widget.notValid', { field: (error as Error).message }))
      }
    }
    if (asText) return attempt.start({ input: text, version: sent })
    try {
      attempt.start({ input: JSON.parse(text), version: sent })
    } catch {
      setBroken(t('models.widget.notJson'))
    }
  }

  if (offline) return <p role="status" data-testid="offline-notice" className="rounded-lg border p-3 text-sm text-muted-foreground">{t('models.widget.offline')}</p>

  const call = attempt.call
  const ready = byContract ? fields.every((f) => (typed[f.name] ?? '').trim()) : !!text.trim()
  const kind: Serving['output'] = serving?.output ?? (contract?.output.labels ? 'labels' : 'json')
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">{t(byContract ? 'models.widget.hintContract' : asText ? 'models.widget.hint' : 'models.widget.hintJson')}</p>
      {queue && served.length > 1 && (
        <label className="flex items-center gap-2 text-sm">
          <span className="text-muted-foreground">{t('models.widget.version')}</span>
          <select className="h-8 rounded-md border bg-background px-2 text-sm" value={version} onChange={(e) => { setChosen(Number(e.target.value)); change() }}>
            {[...served].reverse().map((n) => <option key={n} value={n}>v{n}</option>)}
          </select>
        </label>
      )}
      {byContract ? (
        <div className="space-y-2">
          {fields.map((f) => (
            <label key={f.name} className="block space-y-1 text-sm">
              <span className="font-medium">{f.name}</span> <span className="text-xs text-muted-foreground">{t(`models.widget.kinds.${f.kind}`)}{f.note ? ` · ${f.note}` : ''}</span>
              {f.kind === 'number'
                ? <Input type="number" step="any" value={typed[f.name] ?? ''} onChange={(e) => { setTyped({ ...typed, [f.name]: e.target.value }); change() }} />
                : <Textarea rows={f.kind === 'text' ? 3 : 2} className={f.kind === 'text' ? '' : 'font-mono text-xs'} value={typed[f.name] ?? ''} onChange={(e) => { setTyped({ ...typed, [f.name]: e.target.value }); change() }} />}
            </label>
          ))}
          {contract!.params.length > 0 && (
            <fieldset className="space-y-1.5 rounded-md border p-2.5">
              <legend className="px-1 text-xs text-muted-foreground">{t('models.widget.params')}</legend>
              {contract!.params.map((p) => (
                <label key={p.name} className="flex items-center gap-2 text-sm" title={p.description}>
                  <span className="w-32 truncate font-mono text-xs">{p.name}</span>
                  {p.type === 'choice'
                    ? <select className="h-8 flex-1 rounded-md border bg-background px-2 text-sm" aria-label={p.name} value={set[p.name] ?? ''} onChange={(e) => { setParams({ ...set, [p.name]: e.target.value }); change() }}><option value="">{t('models.widget.default', { value: String(p.default ?? '—') })}</option>{p.choices.map((c) => <option key={c} value={c}>{c}</option>)}</select>
                    : p.type === 'boolean'
                      ? <select className="h-8 flex-1 rounded-md border bg-background px-2 text-sm" aria-label={p.name} value={set[p.name] ?? ''} onChange={(e) => { setParams({ ...set, [p.name]: e.target.value }); change() }}><option value="">{t('models.widget.default', { value: String(p.default ?? '—') })}</option><option value="true">true</option><option value="false">false</option></select>
                      : <Input className="h-8 flex-1" aria-label={p.name} type={p.type === 'integer' || p.type === 'number' ? 'number' : 'text'} step={p.type === 'integer' ? 1 : 'any'} min={p.min ?? undefined} max={p.max ?? undefined} placeholder={t('models.widget.default', { value: String(p.default ?? '—') })} value={set[p.name] ?? ''} onChange={(e) => { setParams({ ...set, [p.name]: e.target.value }); change() }} />}
                </label>
              ))}
            </fieldset>
          )}
        </div>
      ) : (
        <Textarea rows={asText ? 3 : 5} className={asText ? '' : 'font-mono text-xs'} value={text} aria-label={t(asText ? 'models.widget.input' : 'models.widget.inputJson')}
          onChange={(e) => { setText(e.target.value); change() }} />
      )}
      <Button onClick={run} disabled={attempt.isStarting || !ready || call?.status === 'queued' || call?.status === 'running'}><Play />{t('models.widget.run')}</Button>
      {broken && <p role="alert" className="text-sm text-destructive">{broken}</p>}
      {attempt.error && <p role="alert" className="text-sm text-destructive">{t(`models.widget.errors.${predictProblem(attempt.error)}`)}</p>}
      {call && (call.status === 'queued' || call.status === 'running') && <p role="status" data-testid="call-state" className="text-sm text-muted-foreground">{t(`models.widget.${call.status}`)}</p>}
      {call?.status === 'failed' && <p role="alert" className="text-sm text-destructive">{t('models.widget.callFailed', { reason: call.error ?? '' })}</p>}
      {call?.status === 'done' && (
        <div className="space-y-2 rounded-lg border p-3" aria-live="polite">
          <h3 className="text-sm font-medium">{t('models.widget.result')}</h3>
          <Output output={call.output} kind={kind} />
          <p className="text-xs text-muted-foreground">{t('models.widget.took', { ms: call.tookMs ?? 0 })}{call.version ? ` ${t('models.widget.from', { n: call.version })}` : ''}</p>
        </div>
      )}
    </div>
  )
}
