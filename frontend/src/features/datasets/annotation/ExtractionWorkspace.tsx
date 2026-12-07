import { Check, Plus, SkipForward, Trash2, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { hue } from '../components/viewers/seed'
import { useDeleteAnswer, usePutAnswer, type PairDraft, type SpanDraft } from './api/tasks'
import type { ApiLabel, ApiRange, ApiTask } from './api/types'
import { matchesFormat, needsValue } from './format'
import { sameRange, toChars, wordsOf, type Selection } from './passages'
import { SelectableText, type Paint } from './SelectableText'
import { TaskShell, type RowFormProps } from './TaskShell'
import { color } from './ui'

/** Keys 1, 2, 3… and Enter, Escape: not while typing in a field. */
function useKeys(on: (key: string) => void) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.target as HTMLElement).closest('textarea,input')) on(e.key)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })
}

/** What both forms share under the text: skip, take my answer back, send it. */
function Footer({ row, last, open, ready, busy, error, warned, onNext, onRemove, onSubmit }: {
  row: RowFormProps['row']; last: boolean; open: boolean; ready: boolean; busy: boolean; error: unknown; warned: number; onNext: () => void; onRemove: () => void; onSubmit: () => void
}) {
  const { t } = useTranslation()
  return (
    <>
      <ErrorNotice error={error} className="mt-3 text-sm text-destructive" />
      {warned > 0 && <p role="status" className="mt-3 text-sm text-amber-700 dark:text-amber-400">{t('datasets.annotation.api.warned', { count: warned })}</p>}
      <div className="mt-6 flex items-center justify-between gap-2">
        <div className="flex gap-1">
          <Button variant="ghost" disabled={last} onClick={onNext}><SkipForward />{t('datasets.annotation.skip')}</Button>
          {row.mine && open && <Button variant="ghost" disabled={busy} onClick={onRemove}><Trash2 />{t('datasets.annotation.api.remove')}</Button>}
        </div>
        <Button disabled={!open || !ready || busy} onClick={onSubmit}><Check />{t('datasets.annotation.submit')} <kbd className="rounded bg-primary-foreground/20 px-1.5 text-xs">↵</kbd></Button>
      </div>
    </>
  )
}

const kindOf = (l?: ApiLabel) => l?.kind ?? 'entity'

// ---- entities

/** The passages of the text with a label each: they may overlap, and a passage may have several labels. */
function SpansForm({ task, split, row, last, onNext }: RowFormProps) {
  const { t } = useTranslation()
  const words = useMemo(() => wordsOf(row.text), [row.text])
  const [spans, setSpans] = useState<SpanDraft[]>(() => ((row.mine ?? row.proposal?.answer)?.spans ?? []).map((s) => ({ labelId: s.labelId, start: s.start, end: s.end, value: s.value, reason: s.reason })))
  const [selection, setSelection] = useState<Selection | null>(null)
  const put = usePutAnswer(task.id)
  const remove = useDeleteAnswer(task.id)
  const open = task.canAnnotate && task.status === 'open'
  const busy = put.isPending || remove.isPending
  // Entities first, then the semantic ones: the order of the keys 1, 2, 3…
  const ordered = useMemo(() => [...task.labels].sort((a, b) => Number(kindOf(a) === 'semantic') - Number(kindOf(b) === 'semantic')), [task.labels])
  const label = (id: string) => task.labels.find((l) => l.id === id)

  const assign = (labelId: string) => {
    if (!selection || !open) return
    const r = toChars(words, selection)
    const same = (s: SpanDraft) => sameRange(s, r) && s.labelId === labelId
    // Choosing the label a passage already has takes it away.
    setSpans((all) => (all.some(same) ? all.filter((s) => !same(s)) : [...all, { ...r, labelId, value: null, reason: null }].sort((x, y) => x.start - y.start || x.end - y.end)))
  }
  const patch = (s: SpanDraft, p: Partial<SpanDraft>) => setSpans((all) => all.map((x) => (x === s ? { ...x, ...p } : x)))
  const submit = () => {
    if (!open || !spans.length || busy) return
    put.mutate({ split, rowIndex: row.rowIndex, spans: spans.map((s) => ({ ...s, value: s.value?.trim() || null, reason: s.reason?.trim() || null })), proposalId: row.proposal?.id }, { onSuccess: () => { if (!last) onNext() } })
  }
  useKeys((key) => {
    const n = Number(key)
    if (n >= 1 && n <= ordered.length) assign(ordered[n - 1].id)
    else if (key === 'Enter') submit()
    else if (key === 'Escape') setSelection(null)
  })

  const paints: Paint[] = spans.map((s) => ({ range: s, id: s.labelId, tag: label(s.labelId)?.name ?? '', entity: kindOf(label(s.labelId)) === 'entity' }))
  const picked = selection ? toChars(words, selection) : null
  const mismatched = (s: SpanDraft) => !!s.value && !!label(s.labelId) && !matchesFormat(s.value, label(s.labelId)!)

  return (
    <>
      <SelectableText words={words} paints={paints} selection={selection} onSelect={setSelection} disabled={!open}
        menu={ordered.map((l, i) => (
          <button key={l.id} role="menuitem" title={l.description} onClick={() => assign(l.id)} className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted">
            <span className="size-2.5 shrink-0 rounded-full" style={{ background: `hsl(${hue(l.id)} 60% 55%)` }} />
            <span className="flex-1 truncate">{l.name}</span>
            {picked && spans.some((s) => sameRange(s, picked) && s.labelId === l.id) && <Check className="size-3.5 text-primary" />}
            <kbd className="rounded bg-muted px-1.5 text-xs">{i + 1}</kbd>
          </button>
        ))} />

      <div className="mt-4 space-y-4">
        <p className="text-sm text-muted-foreground">{selection ? t('datasets.annotation.pickLabel') : t('datasets.annotation.selectWords')}</p>
        {(['entity', 'semantic'] as const).map((k) => {
          const list = ordered.filter((l) => kindOf(l) === k)
          if (!list.length) return null
          return (
            <div key={k} className="space-y-1.5">
              <h2 className="text-sm font-medium">{t(`datasets.annotation.kinds.${k}.title`)} <span className="font-normal text-muted-foreground">· {t(`datasets.annotation.kinds.${k}.hint`)}</span></h2>
              <div className="grid gap-2 sm:grid-cols-2">
                {list.map((l) => (
                  <Button key={l.id} variant="outline" disabled={!open || !selection} title={l.description} onClick={() => assign(l.id)} style={color(l.id)}
                    className={cn('h-auto justify-start gap-2 py-2 text-left whitespace-normal', picked && spans.some((s) => sameRange(s, picked) && s.labelId === l.id) && 'ring-2 ring-primary')}>
                    <kbd className="rounded bg-background/70 px-1.5 text-xs">{ordered.indexOf(l) + 1}</kbd>
                    <span className="flex flex-col gap-0.5">
                      <span>{l.name}{l.valueType !== 'text' && <span className="ml-2 text-xs font-normal opacity-70">{t(`datasets.annotation.types.${l.valueType}`)}</span>}</span>
                      {l.description && <span className="text-xs font-normal opacity-80">{l.description}</span>}
                      {l.formats.length > 0 && <span className="font-mono text-xs font-normal opacity-80">{l.formats.join('  |  ')}</span>}
                      {l.examples.length > 0 && <span className="text-xs font-normal italic opacity-70">{t('datasets.annotation.ex')} {l.examples.join(' · ')}</span>}
                    </span>
                  </Button>
                ))}
              </div>
            </div>
          )
        })}

        {spans.length > 0 && (
          <ul className="space-y-2 pt-2" aria-label={t('datasets.annotation.api.passages')}>
            {spans.map((s) => (
              <li key={`${s.start}-${s.end}-${s.labelId}`} className="flex flex-wrap items-center gap-2 rounded-lg border p-2 text-sm">
                <span className="rounded-full border px-2 py-0.5 text-xs font-medium" style={color(s.labelId)}>{label(s.labelId)?.name ?? t('datasets.annotation.deletedLabel')}</span>
                <span className="max-w-xs truncate text-muted-foreground">« {row.text.slice(s.start, s.end)} »</span>
                {needsValue(label(s.labelId)) && (
                  <Input className={cn('h-8 w-44 font-mono', mismatched(s) && 'border-destructive')} aria-label={t('datasets.annotation.normalizedValue')} disabled={!open}
                    placeholder={label(s.labelId)?.formats[0] || t('datasets.annotation.normalizedValue')} value={s.value ?? ''} onChange={(e) => patch(s, { value: e.target.value })} />
                )}
                {mismatched(s) && <span role="status" className="text-xs text-destructive">{t('datasets.annotation.formatMismatch', { format: label(s.labelId)?.formats.join(' | ') })}</span>}
                <Input className="h-8 min-w-40 flex-1" aria-label={t('datasets.annotation.spanReason')} placeholder={t('datasets.annotation.spanReason')} disabled={!open} value={s.reason ?? ''} onChange={(e) => patch(s, { reason: e.target.value })} />
                <button type="button" aria-label={t('datasets.annotation.api.removePassage')} disabled={!open} onClick={() => setSpans((all) => all.filter((x) => x !== s))}><X className="size-4" /></button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <Footer row={row} last={last} open={open} ready={spans.length > 0} busy={busy} error={put.error ?? remove.error} warned={put.data?.warnings.length ?? 0} onNext={onNext}
        onRemove={() => remove.mutate({ split, rowIndex: row.rowIndex }, { onSuccess: () => setSpans([]) })} onSubmit={submit} />
    </>
  )
}

// ---- questions and answers

interface PairState { key: number; question: string; answer: string; answerSpan: ApiRange | null; sources: ApiRange[]; reason: string | null }
let pairKey = 0
const emptyPair = (): PairState => ({ key: ++pairKey, question: '', answer: '', answerSpan: null, sources: [], reason: null })

/** Several questions about the text, each with its answer (typed, or a passage) and the passages that support it. */
function PairsForm({ task, split, row, last, onNext }: RowFormProps) {
  const { t } = useTranslation()
  const words = useMemo(() => wordsOf(row.text), [row.text])
  const [pairs, setPairs] = useState<PairState[]>(() => { const start = row.mine ?? row.proposal?.answer; return (start?.pairs.length ? start.pairs.map((p) => ({ key: ++pairKey, question: p.question, answer: p.answer, answerSpan: p.answerSpan, sources: p.sources.map(({ start, end }) => ({ start, end })), reason: p.reason })) : [emptyPair()]) })
  const [active, setActive] = useState(0)
  const [selection, setSelection] = useState<Selection | null>(null)
  const put = usePutAnswer(task.id)
  const remove = useDeleteAnswer(task.id)
  const open = task.canAnnotate && task.status === 'open'
  const busy = put.isPending || remove.isPending
  const current = pairs[Math.min(active, pairs.length - 1)]
  const at = pairs.indexOf(current)
  const patch = (key: number, p: Partial<PairState>) => setPairs((all) => all.map((x) => (x.key === key ? { ...x, ...p } : x)))

  /** The selection is a source of the active question (choosing it again takes it away), or its answer. */
  const addSource = () => {
    if (!selection || !open) return
    const r = toChars(words, selection)
    patch(current.key, { sources: current.sources.some((x) => sameRange(x, r)) ? current.sources.filter((x) => !sameRange(x, r)) : [...current.sources, r].sort((x, y) => x.start - y.start) })
    setSelection(null)
  }
  const useAsAnswer = () => {
    if (!selection || !open) return
    const r = toChars(words, selection)
    patch(current.key, { answer: row.text.slice(r.start, r.end), answerSpan: r })
    setSelection(null)
  }
  const kept = pairs.filter((p) => p.question.trim() || p.answer.trim() || p.sources.length)
  const ready = kept.length > 0 && kept.every((p) => p.question.trim() && p.answer.trim())
  const submit = () => {
    if (!open || !ready || busy) return
    const body: PairDraft[] = kept.map((p) => ({ question: p.question.trim(), answer: p.answer.trim(), answerSpan: p.answerSpan, sources: p.sources, reason: p.reason?.trim() || null }))
    put.mutate({ split, rowIndex: row.rowIndex, pairs: body, proposalId: row.proposal?.id }, { onSuccess: () => { if (!last) onNext() } })
  }
  useKeys((key) => {
    if (key === '1') addSource()
    else if (key === '2') useAsAnswer()
    else if (key === 'Enter') submit()
    else if (key === 'Escape') setSelection(null)
  })

  const paints: Paint[] = pairs.flatMap((p, n) => p.sources.map((range) => ({ range, id: `qa${n}`, tag: `Q${n + 1}` })))
  const menu = (['source', 'answer'] as const).map((k, n) => (
    <button key={k} role="menuitem" onClick={k === 'source' ? addSource : useAsAnswer} className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted">
      <span className="size-2.5 shrink-0 rounded-full" style={{ background: `hsl(${hue(`qa${at}`)} 60% 55%)` }} />
      <span className="flex-1 truncate">{t(`datasets.annotation.qa.use.${k}`, { n: at + 1 })}</span>
      <kbd className="rounded bg-muted px-1.5 text-xs">{n + 1}</kbd>
    </button>
  ))

  return (
    <>
      <SelectableText words={words} paints={paints} underlined={pairs.flatMap((p) => (p.answerSpan ? [p.answerSpan] : []))} selection={selection} onSelect={setSelection} disabled={!open} menu={menu} />

      <div className="mt-4 space-y-3">
        <p className="text-sm text-muted-foreground">{selection ? t('datasets.annotation.qa.pick') : t('datasets.annotation.qa.hint')}</p>
        {pairs.map((p, n) => (
          <div key={p.key} onClick={() => setActive(n)} className={cn('space-y-2 rounded-lg border p-3', n === at && 'ring-2 ring-primary')}>
            <div className="flex items-center gap-2">
              <span className="rounded-full border px-2 py-0.5 text-xs font-medium" style={color(`qa${n}`)}>Q{n + 1}</span>
              <span className="text-xs text-muted-foreground">{n === at ? t('datasets.annotation.qa.active') : t('datasets.annotation.qa.activate')}</span>
              <button type="button" className="ml-auto" aria-label={t('datasets.annotation.api.removePair', { n: n + 1 })} disabled={!open || pairs.length === 1} onClick={(e) => { e.stopPropagation(); setPairs((all) => all.filter((x) => x !== p)) }}><X className="size-4" /></button>
            </div>
            <Input aria-label={`${t('datasets.annotation.qa.question')} ${n + 1}`} placeholder={t('datasets.annotation.qa.question')} disabled={!open} value={p.question} onChange={(e) => patch(p.key, { question: e.target.value })} />
            <Input aria-label={`${t('datasets.annotation.qa.answer')} ${n + 1}`} placeholder={t('datasets.annotation.qa.answerPlaceholder')} disabled={!open} value={p.answer} onChange={(e) => patch(p.key, { answer: e.target.value, answerSpan: null })} />
            {p.sources.length > 0 ? (
              <ul className="space-y-1">
                {p.sources.map((x) => (
                  <li key={`${x.start}-${x.end}`} className="flex items-start gap-2 rounded-md bg-muted/50 px-2 py-1 text-xs">
                    <span className="font-medium">{t('datasets.annotation.qa.source')}</span>
                    <span className="flex-1">« {row.text.slice(x.start, x.end)} »</span>
                    <button type="button" aria-label={t('datasets.annotation.api.removeSource')} disabled={!open} onClick={(e) => { e.stopPropagation(); patch(p.key, { sources: p.sources.filter((y) => y !== x) }) }}><X className="size-3" /></button>
                  </li>
                ))}
              </ul>
            ) : <p className="text-xs text-muted-foreground">{t('datasets.annotation.qa.noSource')}</p>}
          </div>
        ))}
        <Button variant="outline" size="sm" disabled={!open} onClick={() => { setPairs((all) => [...all, emptyPair()]); setActive(pairs.length) }}><Plus />{t('datasets.annotation.qa.add')}</Button>
      </div>

      <Footer row={row} last={last} open={open} ready={ready} busy={busy} error={put.error ?? remove.error} warned={0} onNext={onNext}
        onRemove={() => remove.mutate({ split, rowIndex: row.rowIndex }, { onSuccess: () => setPairs([emptyPair()]) })} onSubmit={submit} />
    </>
  )
}

/** Where one annotates a task of the API that marks passages of the text: entities with labels, or questions with their answers. */
export function ExtractionWorkspace({ owner, name, task }: { owner: string; name: string; task: ApiTask }) {
  return <TaskShell owner={owner} name={name} task={task} form={(props) => (task.type === 'qa' ? <PairsForm {...props} /> : <SpansForm {...props} />)} />
}

