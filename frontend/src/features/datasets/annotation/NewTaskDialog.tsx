import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useCreateTask } from './api/tasks'
import { LabelsEditor, labelsValid } from './LabelsEditor'
import type { LabelDef } from './store'

/** Makes a task of classification on a dataset of the API: a name, the column that holds the text, and the labels. */
export function NewTaskDialog({ dataset, columns, open, onOpenChange }: { dataset: string; columns: string[]; open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation()
  const create = useCreateTask(dataset)
  const [name, setName] = useState('')
  const [column, setColumn] = useState('')
  const [labels, setLabels] = useState<LabelDef[]>([])
  const textColumn = column || (columns.includes('text') ? 'text' : (columns[0] ?? ''))
  const valid = !!name.trim() && !!textColumn && labelsValid(labels)

  const submit = () =>
    create.mutate(
      { name: name.trim(), textColumn, labels: labels.map((l) => ({ name: l.name.trim(), description: l.description.trim() })) },
      { onSuccess: () => { setName(''); setColumn(''); setLabels([]); onOpenChange(false) } },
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
          <LabelsEditor labels={labels} onChange={setLabels} />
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
