import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { cn } from '@/lib/utils'
import { useCreateTask } from './api/tasks'
import type { ApiTaskType } from './api/types'
import { LabelsEditor, labelsValid } from './LabelsEditor'
import type { LabelDef } from './store'

const TYPES: ApiTaskType[] = ['classification', 'ner', 'qa']

/** Makes a task on a dataset of the API: its kind, a name, the column that holds the text, and the labels (none for questions). */
export function NewTaskDialog({ dataset, columns, open, onOpenChange }: { dataset: string; columns: string[]; open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation()
  const create = useCreateTask(dataset)
  const [name, setName] = useState('')
  const [column, setColumn] = useState('')
  const [labels, setLabels] = useState<LabelDef[]>([])
  const [type, setType] = useState<ApiTaskType>('classification')
  const textColumn = column || (columns.includes('text') ? 'text' : (columns[0] ?? ''))
  const valid = !!name.trim() && !!textColumn && (type === 'qa' || labelsValid(labels, type === 'ner' ? 1 : 2))

  const submit = () =>
    create.mutate(
      {
        name: name.trim(), type, textColumn,
        labels: type === 'qa' ? [] : labels.map((l) => ({ name: l.name.trim(), description: l.description.trim(), kind: l.kind, valueType: l.valueType, formats: l.formats, examples: l.examples })),
      },
      { onSuccess: () => { setName(''); setColumn(''); setLabels([]); setType('classification'); onOpenChange(false) } },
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
            <div className="grid gap-2 sm:grid-cols-3" role="group" aria-label={t('datasets.annotation.api.type')}>
              {TYPES.map((k) => (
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
          <div className="space-y-1.5">
            <Label htmlFor="nt-column">{t('datasets.annotation.api.textColumn')}</Label>
            <select id="nt-column" value={textColumn} onChange={(e) => setColumn(e.target.value)} className="h-9 w-full rounded-md border bg-background px-3 text-sm">
              {columns.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <p className="text-xs text-muted-foreground">{t('datasets.annotation.api.textColumnHint')}</p>
          </div>
          {type === 'qa' ? <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">{t('datasets.annotation.api.qaNoLabels')}</p> : <LabelsEditor key={type} labels={labels} onChange={setLabels} showKind={type === 'ner'} min={type === 'ner' ? 1 : 2} />}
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
