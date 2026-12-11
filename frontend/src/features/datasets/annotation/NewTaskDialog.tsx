import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { useCreateTask } from './api/tasks'
import { TaskParameters, TaskTypePicker, useTaskDraft } from './TaskDraft'

/** Makes a task on a dataset of the API: its kind, a name, the column that holds the text, and the labels (none for questions). */
export function NewTaskDialog({ dataset, columns, tabular = false, media, open, onOpenChange }: { dataset: string; columns: string[]; tabular?: boolean; media?: string; open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation()
  const create = useCreateTask(dataset)
  const draft = useTaskDraft({ columns, tabular, media })

  const submit = () => create.mutate(draft.toInput(), { onSuccess: () => { draft.reset(); onOpenChange(false) } })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{t('datasets.annotation.new')}</DialogTitle>
          <DialogDescription>{t('datasets.annotation.api.newHint')}</DialogDescription>
        </DialogHeader>
        <div className="max-h-[55vh] space-y-4 overflow-y-auto pr-1">
          <TaskTypePicker draft={draft} />
          <TaskParameters draft={draft} columns={columns} />
        </div>
        <ErrorNotice error={create.error} />
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>{t('datasets.annotation.cancel')}</Button>
          <Button disabled={!draft.valid || create.isPending} onClick={submit}>{t('datasets.annotation.create')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
