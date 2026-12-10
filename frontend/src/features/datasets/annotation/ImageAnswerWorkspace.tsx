import { Plus, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import { isCaptioning, isRating, isRegional, isShapes, isTracking, type ApiTask } from './api/types'
import { Footer, Picture, useAnswer, useKeys } from './imageParts'
import { KeypointsForm, ShapesForm } from './ImageShapesForms'
import { ScaleInput } from './ScaleInput'
import { RegionsForm } from './RegionsForm'
import { TracksForm } from './TracksForm'
import { TaskShell, type RowFormProps } from './TaskShell'
import { color } from './ui'

// ---- classification: one label, or several

function ClassifyForm(props: RowFormProps) {
  const { t } = useTranslation()
  const { task, row } = props
  const multiple = task.multiple
  // A proposal of a model is where the form starts, until I answer.
  const start = row.mine ?? row.proposal?.answer
  const [chosen, setChosen] = useState<string[]>(start ? (multiple ? start.labels : start.labelId ? [start.labelId] : []) : [])
  const [reason, setReason] = useState(start?.reason ?? '')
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
  const start = row.mine ?? row.proposal?.answer
  const [captions, setCaptions] = useState<string[]>(start?.captions.length ? start.captions : [''])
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
  const start = row.mine ?? row.proposal?.answer
  const [pairs, setPairs] = useState<Pair[]>(start?.pairs.length ? start.pairs.map((p) => ({ key: ++pairKey, question: p.question, answer: p.answer })) : [emptyPair()])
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

// ---- ratings: a number on the scale of the task

function RatingForm(props: RowFormProps) {
  const { t } = useTranslation()
  const { task, row } = props
  const scale = task.scale
  const start = row.mine ?? row.proposal?.answer
  const [value, setValue] = useState<number | undefined>(start?.value ?? undefined)
  const [reason, setReason] = useState(start?.reason ?? '')
  const answer = useAnswer(props, value !== undefined, () => ({ value: value ?? null, reason: reason.trim() || null }))
  // The keys 1 to 9 give the number, when the scale is made of whole numbers from 1 up.
  useKeys((key) => {
    const n = Number(key)
    if (answer.open && scale && n >= 1 && n <= 9 && Number.isInteger(scale.step) && n >= scale.min && n <= scale.max) setValue(n)
    else if (key === 'Enter') answer.submit()
  })
  if (!scale) return null
  return (
    <>
      <Picture row={row} />
      <div className="mt-4 space-y-3">
        <p className="text-xs text-muted-foreground">{t('datasets.annotation.rating.hint', { min: scale.min, max: scale.max })}</p>
        <ScaleInput scale={scale} value={value} onChange={setValue} />
        <div className="space-y-1.5 pt-2">
          <label htmlFor="reason" className="text-sm font-medium">{t('datasets.annotation.reason')} <span className="font-normal text-muted-foreground">({t('datasets.annotation.optional')})</span></label>
          <Textarea id="reason" rows={2} disabled={!answer.open} placeholder={t('datasets.annotation.reasonPlaceholder')} value={reason} onChange={(e) => setReason(e.target.value)} />
        </div>
      </div>
      <Footer props={props} answer={answer} ready={value !== undefined} onTakeBack={() => { setValue(undefined); setReason('') }} />
    </>
  )
}

/** Where one answers about the images, sounds, videos or series of a dataset of the API: a label (or several), descriptions, questions, shapes or points. */
export function ImageAnswerWorkspace({ owner, name, task }: { owner: string; name: string; task: ApiTask }) {
  const form = (props: RowFormProps) => {
    if (isRegional(task.type)) return <RegionsForm {...props} />
    if (isTracking(task.type)) return <TracksForm {...props} />
    if (isShapes(task.type)) return <ShapesForm {...props} />
    if (task.type === 'image_keypoints') return <KeypointsForm {...props} />
    if (isRating(task.type)) return <RatingForm {...props} />
    return isCaptioning(task.type) ? <CaptionForm {...props} /> : task.type === 'image_vqa' ? <QuestionForm {...props} /> : <ClassifyForm {...props} />
  }
  return <TaskShell owner={owner} name={name} task={task} form={form} />
}
