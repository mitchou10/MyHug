import { Check, Plus, SkipForward, Trash2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import { useDeleteAnswer, usePutAnswer, type AnswerInput } from './api/tasks'
import type { ApiTask } from './api/types'
import { TaskShell, type RowFormProps } from './TaskShell'
import { color } from './ui'

/** The image of a row. Its size, when the server knows it, is given to the browser so that the page does not jump. */
function Picture({ row }: Pick<RowFormProps, 'row'>) {
  const { t } = useTranslation()
  const image = row.image
  if (!image) return null
  return (
    <div className="mt-6 flex justify-center rounded-xl border bg-muted/30 p-3">
      <img src={image.url} alt={t('datasets.annotation.image.alt', { path: image.path })} width={image.width ?? undefined} height={image.height ?? undefined} className="max-h-[60vh] w-auto max-w-full object-contain" />
    </div>
  )
}

/** What every form of an image has in common: saving, taking back, the keys and the buttons. */
function useAnswer({ task, split, row, last, onNext }: RowFormProps, ready: boolean, body: () => Omit<AnswerInput, 'split' | 'rowIndex'>) {
  const put = usePutAnswer(task.id)
  const remove = useDeleteAnswer(task.id)
  const open = task.canAnnotate && task.status === 'open'
  const busy = put.isPending || remove.isPending
  const submit = () => {
    if (!open || !ready || busy) return
    put.mutate({ split, rowIndex: row.rowIndex, ...body() }, { onSuccess: () => { if (!last) onNext() } })
  }
  return { put, remove, open, busy, submit, error: put.error ?? remove.error }
}

function Footer({ props, answer, ready, onTakeBack }: { props: RowFormProps; answer: ReturnType<typeof useAnswer>; ready: boolean; onTakeBack: () => void }) {
  const { t } = useTranslation()
  const { row, split, last, onNext } = props
  return (
    <>
      <ErrorNotice error={answer.error} className="mt-3 text-sm text-destructive" />
      <div className="mt-6 flex items-center justify-between gap-2">
        <div className="flex gap-1">
          <Button variant="ghost" disabled={last} onClick={onNext}><SkipForward />{t('datasets.annotation.skip')}</Button>
          {row.mine && answer.open && <Button variant="ghost" disabled={answer.busy} onClick={() => answer.remove.mutate({ split, rowIndex: row.rowIndex }, { onSuccess: onTakeBack })}><Trash2 />{t('datasets.annotation.api.remove')}</Button>}
        </div>
        <Button disabled={!answer.open || !ready || answer.busy} onClick={answer.submit}><Check />{t('datasets.annotation.submit')} <kbd className="rounded bg-primary-foreground/20 px-1.5 text-xs">↵</kbd></Button>
      </div>
    </>
  )
}

/** Keys 1, 2, 3… choose a label, Enter sends: not while typing in a field. */
function useKeys(on: (key: string) => void) {
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest('textarea,input')) return
      on(e.key)
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  })
}

// ---- classification: one label, or several

function ClassifyForm(props: RowFormProps) {
  const { t } = useTranslation()
  const { task, row } = props
  const multiple = task.multiple
  const [chosen, setChosen] = useState<string[]>(row.mine ? (multiple ? row.mine.labels : row.mine.labelId ? [row.mine.labelId] : []) : [])
  const [reason, setReason] = useState(row.mine?.reason ?? '')
  const answer = useAnswer(props, chosen.length > 0, () => ({ ...(multiple ? { labels: chosen } : { labelId: chosen[0] }), reason: reason.trim() || null }))
  const toggle = (id: string) => setChosen((all) => (multiple ? (all.includes(id) ? all.filter((x) => x !== id) : [...all, id]) : [id]))
  useKeys((key) => {
    const n = Number(key)
    if (answer.open && n >= 1 && n <= task.labels.length) toggle(task.labels[n - 1].id)
    else if (key === 'Enter') answer.submit()
  })
  return (
    <>
      <Picture row={row} />
      <div className="mt-4 space-y-2">
        <p className="text-xs text-muted-foreground">{multiple ? t('datasets.annotation.image.several') : t('datasets.annotation.image.single')}</p>
        <div className="grid gap-2 sm:grid-cols-2" role="group" aria-label={t('datasets.annotation.api.labels')}>
          {task.labels.map((l, i) => (
            <Button key={l.id} variant="outline" disabled={!answer.open} aria-pressed={chosen.includes(l.id)} title={l.description} onClick={() => toggle(l.id)}
              className={cn('h-auto justify-start gap-2 py-2 text-left whitespace-normal', chosen.includes(l.id) && 'ring-2 ring-primary')} style={chosen.includes(l.id) ? color(l.id) : undefined}>
              <kbd className="rounded bg-background/70 px-1.5 text-xs">{i + 1}</kbd>
              <span className="flex flex-col gap-0.5"><span>{l.name}</span>{l.description && <span className="text-xs font-normal opacity-80">{l.description}</span>}</span>
            </Button>
          ))}
        </div>
        <div className="space-y-1.5 pt-2">
          <label htmlFor="reason" className="text-sm font-medium">{t('datasets.annotation.reason')} <span className="font-normal text-muted-foreground">({t('datasets.annotation.optional')})</span></label>
          <Textarea id="reason" rows={2} disabled={!answer.open} placeholder={t('datasets.annotation.reasonPlaceholder')} value={reason} onChange={(e) => setReason(e.target.value)} />
        </div>
      </div>
      <Footer props={props} answer={answer} ready={chosen.length > 0} onTakeBack={() => { setChosen([]); setReason('') }} />
    </>
  )
}

// ---- captions

function CaptionForm(props: RowFormProps) {
  const { t } = useTranslation()
  const { row } = props
  const [captions, setCaptions] = useState<string[]>(row.mine?.captions.length ? row.mine.captions : [''])
  const kept = captions.map((c) => c.trim()).filter(Boolean)
  const answer = useAnswer(props, kept.length > 0, () => ({ captions: kept }))
  const patch = (i: number, text: string) => setCaptions((all) => all.map((c, n) => (n === i ? text : c)))
  return (
    <>
      <Picture row={row} />
      <div className="mt-4 space-y-2">
        <p className="text-xs text-muted-foreground">{t('datasets.annotation.image.captionHint')}</p>
        {captions.map((c, i) => (
          <div key={i} className="flex items-start gap-2">
            <Textarea rows={2} aria-label={`${t('datasets.annotation.image.caption')} ${i + 1}`} placeholder={t('datasets.annotation.image.captionPlaceholder')} disabled={!answer.open} value={c} onChange={(e) => patch(i, e.target.value)} />
            {captions.length > 1 && <Button size="icon" variant="ghost" disabled={!answer.open} aria-label={`${t('datasets.annotation.image.removeCaption')} ${i + 1}`} onClick={() => setCaptions((all) => all.filter((_, n) => n !== i))}><X /></Button>}
          </div>
        ))}
        <Button variant="outline" size="sm" disabled={!answer.open || captions.length >= 10} onClick={() => setCaptions((all) => [...all, ''])}><Plus />{t('datasets.annotation.image.addCaption')}</Button>
      </div>
      <Footer props={props} answer={answer} ready={kept.length > 0} onTakeBack={() => setCaptions([''])} />
    </>
  )
}

// ---- questions

interface Pair { key: number; question: string; answer: string }
let pairKey = 0
const emptyPair = (): Pair => ({ key: ++pairKey, question: '', answer: '' })

function QuestionForm(props: RowFormProps) {
  const { t } = useTranslation()
  const { row } = props
  const [pairs, setPairs] = useState<Pair[]>(row.mine?.pairs.length ? row.mine.pairs.map((p) => ({ key: ++pairKey, question: p.question, answer: p.answer })) : [emptyPair()])
  const kept = pairs.filter((p) => p.question.trim() || p.answer.trim())
  const ready = kept.length > 0 && kept.every((p) => p.question.trim() && p.answer.trim())
  const answer = useAnswer(props, ready, () => ({ pairs: kept.map((p) => ({ question: p.question.trim(), answer: p.answer.trim(), answerSpan: null, sources: [], reason: null })) }))
  const patch = (key: number, p: Partial<Pair>) => setPairs((all) => all.map((x) => (x.key === key ? { ...x, ...p } : x)))
  return (
    <>
      <Picture row={row} />
      <div className="mt-4 space-y-3">
        <p className="text-xs text-muted-foreground">{t('datasets.annotation.image.vqa.hint')}</p>
        {pairs.map((p, n) => (
          <div key={p.key} className="space-y-2 rounded-lg border p-3">
            <div className="flex items-center gap-2">
              <Badge variant="outline">{n + 1}</Badge>
              <Input aria-label={`${t('datasets.annotation.image.vqa.question')} ${n + 1}`} placeholder={t('datasets.annotation.image.vqa.question')} disabled={!answer.open} value={p.question} onChange={(e) => patch(p.key, { question: e.target.value })} />
              {pairs.length > 1 && <Button size="icon" variant="ghost" disabled={!answer.open} aria-label={`${t('datasets.annotation.api.removePair')} ${n + 1}`} onClick={() => setPairs((all) => all.filter((x) => x.key !== p.key))}><X /></Button>}
            </div>
            <Input aria-label={`${t('datasets.annotation.image.vqa.answer')} ${n + 1}`} placeholder={t('datasets.annotation.image.vqa.answer')} disabled={!answer.open} value={p.answer} onChange={(e) => patch(p.key, { answer: e.target.value })} />
          </div>
        ))}
        <Button variant="outline" size="sm" disabled={!answer.open || pairs.length >= 50} onClick={() => setPairs((all) => [...all, emptyPair()])}><Plus />{t('datasets.annotation.image.vqa.add')}</Button>
      </div>
      <Footer props={props} answer={answer} ready={ready} onTakeBack={() => setPairs([emptyPair()])} />
    </>
  )
}

/** Where one answers about the images of a dataset of the API: a label (or several), descriptions, or questions. */
export function ImageAnswerWorkspace({ owner, name, task }: { owner: string; name: string; task: ApiTask }) {
  const form = (props: RowFormProps) => (task.type === 'image_caption' ? <CaptionForm {...props} /> : task.type === 'image_vqa' ? <QuestionForm {...props} /> : <ClassifyForm {...props} />)
  return <TaskShell owner={owner} name={name} task={task} form={form} />
}
