import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import type { NewTask } from './api/tasks'
import { hasNoText, isCaptioning, isChoosing, isPreference, isRating, isRegional, isShapes, isWriting, type ApiTaskType } from './api/types'
import { LabelsEditor, labelsValid } from './LabelsEditor'
import { emptyScale, ScaleForm, scaleValid, toScale } from './ScaleForm'
import type { LabelDef } from './store'

const TEXT_TYPES: ApiTaskType[] = ['classification', 'ner', 'qa', 'text_to_text', 'preference']
/** What a table can also be asked: a label or a number for each row. */
const TABLE_TYPES: ApiTaskType[] = ['row_label', 'regression', 'cell_review', 'column_schema']
/** And an image: labels, descriptions, questions, shapes or points. */
const IMAGE_TYPES: ApiTaskType[] = ['image_classification', 'image_caption', 'image_vqa', 'image_detection', 'image_segmentation', 'image_polyline', 'image_keypoints', 'image_rating']

/** What a dataset of this kind of data can be asked. */
export function typesFor(tabular: boolean, media?: string): ApiTaskType[] {
  if (media === 'image') return IMAGE_TYPES
  if (media) return [`${media}_classification`, `${media}_caption`, `${media}_rating`, `${media}_segments`, ...(media === 'audio' ? ['audio_transcription'] : []), ...(media === 'video' ? ['video_tracking'] : [])] as ApiTaskType[]
  return tabular ? [...TABLE_TYPES, ...TEXT_TYPES] : TEXT_TYPES
}

/** What is being filled in to make a task: its kind, its name and its parameters, with what makes it valid. */
export function useTaskDraft({ columns, tabular = false, media }: { columns: string[]; tabular?: boolean; media?: string }) {
  const [name, setName] = useState('')
  const [column, setColumn] = useState('')
  const [labels, setLabels] = useState<LabelDef[]>([])
  const types = typesFor(tabular, media)
  const first = types[0]
  const [type, setType] = useState<ApiTaskType>(first)
  const [multiple, setMultiple] = useState(false)
  const [maxPoints, setMaxPoints] = useState('')
  const [tracks, setTracks] = useState('')
  const [reference, setReference] = useState('')
  const [instruction, setInstruction] = useState('')
  const [maxAnswers, setMaxAnswers] = useState('1')
  const [prompt, setPrompt] = useState('')
  const [outputA, setOutputA] = useState('')
  const [outputB, setOutputB] = useState('')
  const [criteria, setCriteria] = useState('')
  const [scale, setScale] = useState(emptyScale)
  const scaled = type === 'regression' || isRating(type)
  const needsLabels = !['qa', 'regression', 'image_vqa', 'audio_transcription', 'text_to_text', 'preference'].includes(type) && !isCaptioning(type) && !isRating(type)
  /** Two labels to choose from; one when they are what to look for (entities, problems, roles). */
  const minLabels = ['ner', 'cell_review', 'column_schema', 'image_detection', 'image_segmentation', 'image_polyline', 'image_keypoints', 'audio_segments', 'video_segments', 'video_tracking', 'timeseries_segments', 'audio_transcription'].includes(type) ? 1 : 2
  const textColumn = column || (columns.includes('text') ? 'text' : (columns[0] ?? ''))
  const shapes = isShapes(type)
  const limit = Number(maxPoints)
  const limitValid = !shapes || !maxPoints.trim() || (Number.isInteger(limit) && limit >= 3 && limit <= 5000)
  // The outputs are most often the last columns, after the prompt.
  const firstOutput = outputA || columns[Math.max(0, columns.length - 2)] || ''
  const secondOutput = outputB || columns.find((c, i) => i === columns.length - 1 && c !== firstOutput) || columns.find((c) => c !== firstOutput) || ''
  const criteriaList = criteria.split(',').map((x) => x.trim()).filter(Boolean)
  const outputsValid = !isPreference(type) || (!!firstOutput && !!secondOutput && firstOutput !== secondOutput && criteriaList.length <= 12 && prompt !== firstOutput && prompt !== secondOutput)
  const valid = outputsValid && limitValid && !!name.trim() && (hasNoText(type) || !!textColumn) && (!needsLabels || labelsValid(labels, minLabels)) && (!scaled || scaleValid(toScale(scale))) && (!isWriting(type) || (Number.isInteger(Number(maxAnswers)) && Number(maxAnswers) >= 1 && Number(maxAnswers) <= 5))

  const toInput = (): NewTask => ({
    name: name.trim(), type, multiple: isChoosing(type) && multiple, maxPoints: shapes && maxPoints.trim() ? limit : undefined, tracks: isRegional(type) ? tracks.split(',').map((x) => x.trim()).filter(Boolean) : undefined, textColumn: hasNoText(type) ? undefined : textColumn, scale: scaled ? toScale(scale) : undefined,
    ...(isWriting(type) ? { referenceColumn: reference || undefined, instruction: instruction.trim() || undefined, maxAnswers: Number(maxAnswers) } : {}),
    ...(isPreference(type) ? { promptColumn: prompt || undefined, outputColumns: [firstOutput, secondOutput], criteria: criteriaList, instruction: instruction.trim() || undefined } : {}),
    labels: !needsLabels ? [] : labels.map((l) => ({ name: l.name.trim(), description: l.description.trim(), kind: l.kind, valueType: l.valueType, formats: l.formats, examples: l.examples })),
  })
  const reset = () => { setName(''); setColumn(''); setLabels([]); setScale(emptyScale); setType(first); setMultiple(false); setMaxPoints(''); setReference(''); setInstruction(''); setMaxAnswers('1'); setPrompt(''); setOutputA(''); setOutputB(''); setCriteria('') }

  return { types, type, setType, name, setName, textColumn, setColumn, labels, setLabels, multiple, setMultiple, maxPoints, setMaxPoints, tracks, setTracks, reference, setReference, instruction, setInstruction, maxAnswers, setMaxAnswers, prompt, setPrompt, firstOutput, secondOutput, setOutputA, setOutputB, criteria, setCriteria, scale, setScale, scaled, needsLabels, minLabels, shapes, limitValid, valid, toInput, reset }
}

export type TaskDraft = ReturnType<typeof useTaskDraft>

/** What to ask: one card for each kind of task the data allows. */
export function TaskTypePicker({ draft }: { draft: TaskDraft }) {
  const { t } = useTranslation()
  return (
    <div className="space-y-1.5">
      <Label>{t('datasets.annotation.api.type')}</Label>
      <div className="grid gap-2 sm:grid-cols-2" role="group" aria-label={t('datasets.annotation.api.type')}>
        {draft.types.map((k) => (
          <button key={k} type="button" aria-pressed={draft.type === k} onClick={() => draft.setType(k)}
            className={cn('rounded-lg border p-2.5 text-left text-sm transition-colors hover:bg-muted/50', draft.type === k && 'border-primary bg-muted/50')}>
            <div className="font-medium">{t(`datasets.annotation.tasks.${k}.title`)}</div>
            <div className="text-xs text-muted-foreground">{t(`datasets.annotation.tasks.${k}.hint`)}</div>
          </button>
        ))}
      </div>
    </div>
  )
}

/** How to ask it: the name, the column that holds the text, the labels or the scale, and what is particular to the kind. */
export function TaskParameters({ draft, columns }: { draft: TaskDraft; columns: string[] }) {
  const { t } = useTranslation()
  const { type, textColumn, shapes, scaled } = draft
  return (
    <div className="space-y-4">
      <div className="space-y-1.5">
        <Label htmlFor="nt-name">{t('datasets.annotation.name')}</Label>
        <Input id="nt-name" autoFocus value={draft.name} onChange={(e) => draft.setName(e.target.value)} />
      </div>
      {!hasNoText(type) && <div className="space-y-1.5">
        <Label htmlFor="nt-column">{t('datasets.annotation.api.textColumn')}</Label>
        <select id="nt-column" value={textColumn} onChange={(e) => draft.setColumn(e.target.value)} className="h-9 w-full rounded-md border bg-background px-3 text-sm">
          {columns.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <p className="text-xs text-muted-foreground">{t('datasets.annotation.api.textColumnHint')}</p>
      </div>}
      {isWriting(type) && <>
        <div className="space-y-1.5">
          <Label htmlFor="nt-reference">{t('datasets.annotation.write.referenceColumn')}</Label>
          <select id="nt-reference" value={draft.reference} onChange={(e) => draft.setReference(e.target.value)} className="h-9 w-full rounded-md border bg-background px-3 text-sm">
            <option value="">{t('datasets.annotation.write.noReference')}</option>
            {columns.filter((c) => c !== textColumn).map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <p className="text-xs text-muted-foreground">{t('datasets.annotation.write.referenceHint')}</p>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="nt-instruction">{t('datasets.annotation.write.instruction')}</Label>
          <Textarea id="nt-instruction" rows={2} maxLength={1000} placeholder={t('datasets.annotation.write.instructionPlaceholder')} value={draft.instruction} onChange={(e) => draft.setInstruction(e.target.value)} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="nt-answers">{t('datasets.annotation.write.maxAnswers')}</Label>
          <Input id="nt-answers" type="number" min={1} max={5} className="w-24" value={draft.maxAnswers} onChange={(e) => draft.setMaxAnswers(e.target.value)} />
        </div>
      </>}
      {isPreference(type) && <>
        <div className="space-y-1.5">
          <Label htmlFor="nt-prompt">{t('datasets.annotation.preference.promptColumn')}</Label>
          <select id="nt-prompt" value={draft.prompt} onChange={(e) => draft.setPrompt(e.target.value)} className="h-9 w-full rounded-md border bg-background px-3 text-sm">
            <option value="">{t('datasets.annotation.preference.noPrompt')}</option>
            {columns.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="nt-out-a">{t('datasets.annotation.preference.outputAColumn')}</Label>
            <select id="nt-out-a" value={draft.firstOutput} onChange={(e) => draft.setOutputA(e.target.value)} className="h-9 w-full rounded-md border bg-background px-3 text-sm">
              {columns.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="nt-out-b">{t('datasets.annotation.preference.outputBColumn')}</Label>
            <select id="nt-out-b" value={draft.secondOutput} onChange={(e) => draft.setOutputB(e.target.value)} className="h-9 w-full rounded-md border bg-background px-3 text-sm">
              {columns.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
        </div>
        <p className="-mt-2 text-xs text-muted-foreground">{t('datasets.annotation.preference.outputsHint')}</p>
        <div className="space-y-1.5">
          <Label htmlFor="nt-criteria">{t('datasets.annotation.preference.criteria')}</Label>
          <Input id="nt-criteria" placeholder={t('datasets.annotation.preference.criteriaPlaceholder')} value={draft.criteria} onChange={(e) => draft.setCriteria(e.target.value)} />
          <p className="text-xs text-muted-foreground">{t('datasets.annotation.preference.criteriaHint')}</p>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="nt-pinstruction">{t('datasets.annotation.preference.instruction')}</Label>
          <Textarea id="nt-pinstruction" rows={2} maxLength={1000} placeholder={t('datasets.annotation.preference.instructionPlaceholder')} value={draft.instruction} onChange={(e) => draft.setInstruction(e.target.value)} />
        </div>
      </>}
      {isChoosing(type) && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={draft.multiple} onChange={(e) => draft.setMultiple(e.target.checked)} />{t('datasets.annotation.image.multiple')}</label>}
      {shapes && <div className="space-y-1.5"><Label htmlFor="nt-max">{t('datasets.annotation.image.maxPoints')}</Label><Input id="nt-max" inputMode="numeric" placeholder="500" value={draft.maxPoints} aria-invalid={!draft.limitValid} onChange={(e) => draft.setMaxPoints(e.target.value)} /></div>}
      {isRegional(type) && <div className="space-y-1.5"><Label htmlFor="nt-tracks">{t('datasets.annotation.regions.tracks')}</Label><Input id="nt-tracks" placeholder={t('datasets.annotation.regions.tracksPlaceholder')} value={draft.tracks} onChange={(e) => draft.setTracks(e.target.value)} /></div>}
      {type === 'image_keypoints' && <p className="text-xs text-muted-foreground">{t('datasets.annotation.image.keypointsHint')}</p>}
      {isPreference(type) ? <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">{t('datasets.annotation.preference.noLabels')}</p> : type === 'image_vqa' || isCaptioning(type) || isWriting(type) ? <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">{t('datasets.annotation.api.qaNoLabels')}</p> : scaled ? <ScaleForm value={draft.scale} onChange={draft.setScale} /> : type === 'qa' ? <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">{t('datasets.annotation.api.qaNoLabels')}</p> : <LabelsEditor key={type} labels={draft.labels} onChange={draft.setLabels} showKind={type === 'ner'} min={draft.minLabels} />}
    </div>
  )
}
