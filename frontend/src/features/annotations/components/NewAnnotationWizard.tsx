import { Check, Search } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { useDataset, useDatasetList } from '@/features/datasets/api/datasets'
import { useCreateTask } from '@/features/datasets/annotation/api/tasks'
import { TaskParameters, TaskTypePicker, useTaskDraft } from '@/features/datasets/annotation/TaskDraft'
import type { Dataset } from '@/features/datasets/mockData'
import { cn } from '@/lib/utils'

const STEPS = ['dataset', 'task', 'settings'] as const
type Step = (typeof STEPS)[number]

function Stepper({ step }: { step: Step }) {
  const { t } = useTranslation()
  const at = STEPS.indexOf(step)
  return (
    <ol className="flex items-center gap-2 text-sm" aria-label={t('annotations.wizard.steps')}>
      {STEPS.map((s, i) => (
        <li key={s} className="flex items-center gap-2" aria-current={s === step ? 'step' : undefined}>
          {i > 0 && <span className="h-px w-6 bg-border" aria-hidden />}
          <span className={cn('flex size-6 items-center justify-center rounded-full border text-xs', i < at && 'border-primary bg-primary text-primary-foreground', i === at && 'border-primary font-semibold')}>
            {i < at ? <Check className="size-3.5" aria-hidden /> : i + 1}
          </span>
          <span className={cn(i === at ? 'font-medium' : 'text-muted-foreground')}>{t(`annotations.wizard.step.${s}`)}</span>
        </li>
      ))}
    </ol>
  )
}

/** Step 1: which dataset the task is for. */
function DatasetStep({ picked, onPick }: { picked: string | null; onPick: (address: string) => void }) {
  const { t } = useTranslation()
  const [q, setQ] = useState('')
  const list = useDatasetList({ q: useDeferredValue(q), modality: null, sort: 'updated' })
  return (
    <div className="space-y-3">
      <div className="relative">
        <Search className="absolute top-2.5 left-2.5 size-4 text-muted-foreground" aria-hidden />
        <Input className="pl-8" autoFocus aria-label={t('datasets.search')} placeholder={t('datasets.search')} value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {list.isError ? <ErrorNotice error={list.error} /> : list.isLoading ? (
        <div className="space-y-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-14 rounded-lg" />)}</div>
      ) : list.items.length ? (
        <div className="max-h-[40vh] space-y-2 overflow-y-auto pr-1" role="group" aria-label={t('annotations.wizard.step.dataset')}>
          {list.items.map((d) => {
            const address = `${d.owner}/${d.name}`
            return (
              <button key={d.id} type="button" aria-pressed={picked === address} onClick={() => onPick(address)}
                className={cn('flex w-full items-start justify-between gap-3 rounded-lg border p-3 text-left text-sm transition-colors hover:bg-muted/50', picked === address && 'border-primary bg-muted/50')}>
                <span className="min-w-0">
                  <span className="block truncate font-medium">{address}</span>
                  {d.description && <span className="block truncate text-xs text-muted-foreground">{d.description}</span>}
                </span>
                <Badge variant="secondary" className="shrink-0">{t(`datasets.modalities.${d.modality}`)}</Badge>
              </button>
            )
          })}
          {list.hasMore && <Button variant="ghost" size="sm" className="w-full" disabled={list.loadingMore} onClick={list.loadMore}>{t('models.more', { count: list.total - list.items.length })}</Button>}
        </div>
      ) : <p className="py-6 text-center text-sm text-muted-foreground">{t('datasets.none')}</p>}
    </div>
  )
}

/** Steps 2 and 3, for the chosen dataset: the draft lives here, so that it starts again when another dataset is chosen. */
function TaskSteps({ dataset, step, onStep, onClose }: { dataset: Dataset; step: Step; onStep: (s: Step) => void; onClose: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const address = `${dataset.owner}/${dataset.name}`
  const media = ['image', 'audio', 'video', 'timeseries'].includes(dataset.modality) ? dataset.modality : undefined
  const draft = useTaskDraft({ columns: dataset.columns, tabular: dataset.modality === 'tabular', media })
  const create = useCreateTask(address)
  const submit = () => create.mutate(draft.toInput(), { onSuccess: (task) => { onClose(); void navigate(`/datasets/${address}/annotate/${task.id}`) } })

  return (
    <>
      <div className="max-h-[50vh] space-y-4 overflow-y-auto pr-1">
        {step === 'task' ? <TaskTypePicker draft={draft} /> : <TaskParameters draft={draft} columns={dataset.columns} />}
      </div>
      {step === 'settings' && <ErrorNotice error={create.error} />}
      <DialogFooter>
        <Button variant="ghost" onClick={() => onStep(step === 'task' ? 'dataset' : 'task')}>{t('annotations.wizard.back')}</Button>
        {step === 'task'
          ? <Button onClick={() => onStep('settings')}>{t('annotations.wizard.next')}</Button>
          : <Button disabled={!draft.valid || create.isPending} onClick={submit}>{t('datasets.annotation.create')}</Button>}
      </DialogFooter>
    </>
  )
}

/** A new task of annotation, step by step: the dataset, then what to ask, then how. It ends on the task, ready to annotate. */
export function NewAnnotationWizard({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation()
  const [step, setStep] = useState<Step>('dataset')
  const [picked, setPicked] = useState<string | null>(null)
  const [owner, name] = (picked ?? '/').split('/')
  const dataset = useDataset(owner || undefined, name || undefined)
  const chosen = picked && dataset.data?.canEdit ? dataset.data : undefined
  const refused = !!picked && !!dataset.data && !dataset.data.canEdit

  const close = (o: boolean) => {
    if (!o) { setStep('dataset'); setPicked(null) }
    onOpenChange(o)
  }

  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t('annotations.wizard.title')}</DialogTitle>
          <DialogDescription>{t(`annotations.wizard.hint.${step}`)}</DialogDescription>
        </DialogHeader>
        <Stepper step={step} />
        {step === 'dataset' ? (
          <>
            <DatasetStep picked={picked} onPick={setPicked} />
            {refused && <p role="alert" className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">{t('annotations.wizard.refused')}</p>}
            {picked && dataset.isError && <ErrorNotice error={dataset.error} />}
            <DialogFooter>
              <Button variant="ghost" onClick={() => close(false)}>{t('datasets.annotation.cancel')}</Button>
              <Button disabled={!chosen} onClick={() => setStep('task')}>{t('annotations.wizard.next')}</Button>
            </DialogFooter>
          </>
        ) : chosen ? <TaskSteps key={picked} dataset={chosen} step={step} onStep={setStep} onClose={() => close(false)} /> : null}
      </DialogContent>
    </Dialog>
  )
}
