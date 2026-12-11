import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Label } from '@/components/ui/label'
import { useProgress, useSaveTask } from './api/tasks'
import { isPreference, isRating, isWriting, type ApiTask } from './api/types'
import { LabelsEditor, labelsValid } from './LabelsEditor'
import { ScaleForm, scaleValid, toDraft, toScale } from './ScaleForm'
import type { LabelDef } from './store'

const toDefs = (task: ApiTask): LabelDef[] => task.labels.map((l) => ({ id: l.id, name: l.name, description: l.description, kind: l.kind, valueType: l.valueType, formats: l.formats, examples: l.examples }))

/** For the people who can edit the dataset: rename the task, close it or open it again, and change its labels (answers keep theirs). */
export function EditTaskDialog({ task, open, onOpenChange }: { task: ApiTask; open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation()
  const save = useSaveTask(task)
  const progress = useProgress(task.id)
  const [name, setName] = useState(task.name)
  const [status, setStatus] = useState(task.status)
  const [labels, setLabels] = useState(() => toDefs(task))
  const [scale, setScale] = useState(() => (task.scale ? toDraft(task.scale) : null))
  const [instruction, setInstruction] = useState(task.instruction)
  const usage = Object.fromEntries((progress.data?.byLabel ?? []).map((b) => [b.labelId, b.answers]))
  const ner = task.type === 'ner'
  const minLabels = ['ner', 'cell_review', 'column_schema'].includes(task.type) ? 1 : 2
  const noLabels = task.type === 'qa' || task.type === 'regression' || isRating(task.type) || isWriting(task.type) || isPreference(task.type)
  const valid = !!name.trim() && (noLabels || labelsValid(labels, minLabels)) && (!scale || scaleValid(toScale(scale)))

  return (
    <Dialog open={open} onOpenChange={(o) => { if (o) { setName(task.name); setStatus(task.status); setLabels(toDefs(task)); setScale(task.scale ? toDraft(task.scale) : null); setInstruction(task.instruction) } onOpenChange(o) }}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{t('datasets.annotation.editTask')} · {task.name}</DialogTitle>
          <DialogDescription>{t('datasets.annotation.editLabelsHint')}</DialogDescription>
        </DialogHeader>
        <div className="max-h-[55vh] space-y-4 overflow-y-auto pr-1">
          <div className="space-y-1.5">
            <Label htmlFor="et-name">{t('datasets.annotation.name')}</Label>
            <Input id="et-name" value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="flex items-center justify-between gap-3 rounded-lg border p-3">
            <div>
              <p className="text-sm font-medium">{t(`datasets.annotation.api.status.${status}`)}</p>
              <p className="text-xs text-muted-foreground">{t(`datasets.annotation.api.statusHint.${status}`)}</p>
            </div>
            <Button type="button" variant="outline" size="sm" onClick={() => setStatus(status === 'open' ? 'closed' : 'open')}>{t(`datasets.annotation.api.${status === 'open' ? 'close' : 'reopen'}`)}</Button>
          </div>
          {scale && <ScaleForm value={scale} onChange={setScale} />}
          {(isWriting(task.type) || isPreference(task.type)) && <div className="space-y-1.5"><Label htmlFor="et-instruction">{t('datasets.annotation.write.instruction')}</Label><Textarea id="et-instruction" rows={2} maxLength={1000} value={instruction} onChange={(e) => setInstruction(e.target.value)} /></div>}
          {!noLabels && <LabelsEditor labels={labels} onChange={setLabels} usage={usage} showKind={ner} min={minLabels} />}
        </div>
        <ErrorNotice error={save.error} />
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>{t('datasets.annotation.cancel')}</Button>
          <Button disabled={!valid || save.isPending} onClick={() => save.mutate({ name: name.trim(), status, scale: scale ? toScale(scale) : undefined, instruction: isWriting(task.type) || isPreference(task.type) ? instruction.trim() : undefined, labels: labels.map((l) => ({ id: l.id, name: l.name.trim(), description: l.description.trim(), ...(ner ? { kind: l.kind, valueType: l.valueType, formats: l.formats, examples: l.examples } : {}) })) }, { onSuccess: () => onOpenChange(false) })}>{t('datasets.annotation.save')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
