import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Label } from '@/components/ui/label'
import { cn } from '@/lib/utils'
import { useCreateTask } from './api/tasks'
import { hasNoText, isCaptioning, isChoosing, isRating, isRegional, isShapes, isWriting, type ApiTaskType } from './api/types'
import { LabelsEditor, labelsValid } from './LabelsEditor'
import { emptyScale, ScaleForm, scaleValid, toScale } from './ScaleForm'
import type { LabelDef } from './store'

const TEXT_TYPES: ApiTaskType[] = ['classification', 'ner', 'qa', 'text_to_text']
/** What a table can also be asked: a label or a number for each row. */
const TABLE_TYPES: ApiTaskType[] = ['row_label', 'regression', 'cell_review', 'column_schema']
/** And an image: labels, descriptions, questions, shapes or points. */
const IMAGE_TYPES: ApiTaskType[] = ['image_classification', 'image_caption', 'image_vqa', 'image_detection', 'image_segmentation', 'image_polyline', 'image_keypoints', 'image_rating']

/** Makes a task on a dataset of the API: its kind, a name, the column that holds the text, and the labels (none for questions). */
export function NewTaskDialog({ dataset, columns, tabular = false, media, open, onOpenChange }: { dataset: string; columns: string[]; tabular?: boolean; media?: string; open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation()
  const create = useCreateTask(dataset)
  const [name, setName] = useState('')
  const [column, setColumn] = useState('')
  const [labels, setLabels] = useState<LabelDef[]>([])
  const image = media === 'image'
  const first: ApiTaskType = media && !image ? (`${media}_classification` as ApiTaskType) : image ? 'image_classification' : tabular ? 'row_label' : 'classification'
  const [type, setType] = useState<ApiTaskType>(first)
  const [multiple, setMultiple] = useState(false)
  const [maxPoints, setMaxPoints] = useState('')
  const [tracks, setTracks] = useState('')
  const [reference, setReference] = useState('')
  const [instruction, setInstruction] = useState('')
  const [maxAnswers, setMaxAnswers] = useState('1')
  const [scale, setScale] = useState(emptyScale)
  const types = media && !image ? ([`${media}_classification`, `${media}_caption`, `${media}_rating`, `${media}_segments`, ...(media === 'audio' ? ['audio_transcription'] : []), ...(media === 'video' ? ['video_tracking'] : [])] as ApiTaskType[]) : image ? IMAGE_TYPES : tabular ? [...TABLE_TYPES, ...TEXT_TYPES] : TEXT_TYPES
  const scaled = type === 'regression' || isRating(type)
  const needsLabels = !['qa', 'regression', 'image_vqa', 'audio_transcription', 'text_to_text'].includes(type) && !isCaptioning(type) && !isRating(type)
  /** Two labels to choose from; one when they are what to look for (entities, problems, roles). */
  const minLabels = ['ner', 'cell_review', 'column_schema', 'image_detection', 'image_segmentation', 'image_polyline', 'image_keypoints', 'audio_segments', 'video_segments', 'video_tracking', 'timeseries_segments', 'audio_transcription'].includes(type) ? 1 : 2
  const textColumn = column || (columns.includes('text') ? 'text' : (columns[0] ?? ''))
  const shapes = isShapes(type)
  const limit = Number(maxPoints)
  const limitValid = !shapes || !maxPoints.trim() || (Number.isInteger(limit) && limit >= 3 && limit <= 5000)
  const valid = limitValid && !!name.trim() && (hasNoText(type) || !!textColumn) && (!needsLabels || labelsValid(labels, minLabels)) && (!scaled || scaleValid(toScale(scale))) && (!isWriting(type) || (Number.isInteger(Number(maxAnswers)) && Number(maxAnswers) >= 1 && Number(maxAnswers) <= 5))

  const submit = () =>
    create.mutate(
      {
        name: name.trim(), type, multiple: isChoosing(type) && multiple, maxPoints: shapes && maxPoints.trim() ? limit : undefined, tracks: isRegional(type) ? tracks.split(',').map((x) => x.trim()).filter(Boolean) : undefined, textColumn: hasNoText(type) ? undefined : textColumn, scale: scaled ? toScale(scale) : undefined,
        ...(isWriting(type) ? { referenceColumn: reference || undefined, instruction: instruction.trim() || undefined, maxAnswers: Number(maxAnswers) } : {}),
        labels: !needsLabels ? [] : labels.map((l) => ({ name: l.name.trim(), description: l.description.trim(), kind: l.kind, valueType: l.valueType, formats: l.formats, examples: l.examples })),
      },
      { onSuccess: () => { setName(''); setColumn(''); setLabels([]); setScale(emptyScale); setType(first); setMultiple(false); setMaxPoints(''); setReference(''); setInstruction(''); setMaxAnswers('1'); onOpenChange(false) } },
    )

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{t('datasets.annotation.new')}</DialogTitle>
          <DialogDescription>{t('datasets.annotation.api.newHint')}</DialogDescription>
        </DialogHeader>
        <div className="max-h-[55vh] space-y-4 overflow-y-auto pr-1">
          <div className="space-y-1.5">
            <Label>{t('datasets.annotation.api.type')}</Label>
            <div className="grid gap-2 sm:grid-cols-2" role="group" aria-label={t('datasets.annotation.api.type')}>
              {types.map((k) => (
                <button key={k} type="button" aria-pressed={type === k} onClick={() => setType(k)}
                  className={cn('rounded-lg border p-2.5 text-left text-sm transition-colors hover:bg-muted/50', type === k && 'border-primary bg-muted/50')}>
                  <div className="font-medium">{t(`datasets.annotation.tasks.${k}.title`)}</div>
                  <div className="text-xs text-muted-foreground">{t(`datasets.annotation.tasks.${k}.hint`)}</div>
                </button>
              ))}
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="nt-name">{t('datasets.annotation.name')}</Label>
            <Input id="nt-name" autoFocus value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          {!hasNoText(type) && <div className="space-y-1.5">
            <Label htmlFor="nt-column">{t('datasets.annotation.api.textColumn')}</Label>
            <select id="nt-column" value={textColumn} onChange={(e) => setColumn(e.target.value)} className="h-9 w-full rounded-md border bg-background px-3 text-sm">
              {columns.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <p className="text-xs text-muted-foreground">{t('datasets.annotation.api.textColumnHint')}</p>
          </div>}
          {isWriting(type) && <>
            <div className="space-y-1.5">
              <Label htmlFor="nt-reference">{t('datasets.annotation.write.referenceColumn')}</Label>
              <select id="nt-reference" value={reference} onChange={(e) => setReference(e.target.value)} className="h-9 w-full rounded-md border bg-background px-3 text-sm">
                <option value="">{t('datasets.annotation.write.noReference')}</option>
                {columns.filter((c) => c !== textColumn).map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
              <p className="text-xs text-muted-foreground">{t('datasets.annotation.write.referenceHint')}</p>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="nt-instruction">{t('datasets.annotation.write.instruction')}</Label>
              <Textarea id="nt-instruction" rows={2} maxLength={1000} placeholder={t('datasets.annotation.write.instructionPlaceholder')} value={instruction} onChange={(e) => setInstruction(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="nt-answers">{t('datasets.annotation.write.maxAnswers')}</Label>
              <Input id="nt-answers" type="number" min={1} max={5} className="w-24" value={maxAnswers} onChange={(e) => setMaxAnswers(e.target.value)} />
            </div>
          </>}
          {isChoosing(type) && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={multiple} onChange={(e) => setMultiple(e.target.checked)} />{t('datasets.annotation.image.multiple')}</label>}
          {shapes && <div className="space-y-1.5"><Label htmlFor="nt-max">{t('datasets.annotation.image.maxPoints')}</Label><Input id="nt-max" inputMode="numeric" placeholder="500" value={maxPoints} aria-invalid={!limitValid} onChange={(e) => setMaxPoints(e.target.value)} /></div>}
          {isRegional(type) && <div className="space-y-1.5"><Label htmlFor="nt-tracks">{t('datasets.annotation.regions.tracks')}</Label><Input id="nt-tracks" placeholder={t('datasets.annotation.regions.tracksPlaceholder')} value={tracks} onChange={(e) => setTracks(e.target.value)} /></div>}
          {type === 'image_keypoints' && <p className="text-xs text-muted-foreground">{t('datasets.annotation.image.keypointsHint')}</p>}
          {type === 'image_vqa' || isCaptioning(type) || isWriting(type) ? <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">{t('datasets.annotation.api.qaNoLabels')}</p> : scaled ? <ScaleForm value={scale} onChange={setScale} /> : type === 'qa' ? <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">{t('datasets.annotation.api.qaNoLabels')}</p> : <LabelsEditor key={type} labels={labels} onChange={setLabels} showKind={type === 'ner'} min={minLabels} />}
        </div>
        <ErrorNotice error={create.error} />
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>{t('datasets.annotation.cancel')}</Button>
          <Button disabled={!valid || create.isPending} onClick={submit}>{t('datasets.annotation.create')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
