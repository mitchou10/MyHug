import { Dumbbell, Lock, Pencil, Plus, Sparkles, Users } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { formatCount } from '../format'
import type { Dataset } from '../mockData'
import { useProgress, useTasks } from './api/tasks'
import { ModelsTrainedOnDataset } from '@/features/models/components/ModelsTrainedOnDataset'
import { isElement, isProposableImage, isProposableTimed, type ApiTask } from './api/types'
import { ApiPreannotationDialog } from './ApiPreannotationDialog'
import { EditTaskDialog } from './EditTaskDialog'
import { NewTaskDialog } from './NewTaskDialog'
import { TrainingDialog } from './TrainingDialog'

/** The kinds of task whose answers a trainer is given (the platform scores the first three itself). */
const TRAINABLE = ['classification', 'row_label', 'regression', 'ner', 'qa']

/** The kinds of data whose text can be annotated for now (the others have their own issues). */
const CLASSIFIABLE = ['text', 'tabular', 'image', 'audio', 'video', 'timeseries']

/** What the answers on the images of a task can be exported to (the server makes the file: the first format is its default). */
const EXPORTS: Partial<Record<ApiTask['type'], string[]>> = {
  image_classification: ['parquet', 'jsonl'], image_caption: ['jsonl'], image_vqa: ['jsonl'],
  image_detection: ['coco', 'yolo', 'voc'], image_segmentation: ['coco', 'masks'], image_polyline: ['geojson'], image_keypoints: ['coco'],
  text_to_text: ['jsonl', 'csv'], preference: ['jsonl', 'csv'], image_rating: ['jsonl', 'csv'], audio_rating: ['jsonl', 'csv'], video_rating: ['jsonl', 'csv'], timeseries_rating: ['jsonl', 'csv'],
}

function TaskCard({ task, address, onEdit }: { task: ApiTask; address: string; onEdit: () => void }) {
  const { t } = useTranslation()
  const [pre, setPre] = useState(false)
  const [train, setTrain] = useState(false)
  const progress = useProgress(task.id)
  const total = progress.data?.total ?? 0
  const mine = progress.data?.mineSubmitted ?? 0
  return (
    <Card className="relative transition-colors hover:bg-muted/40">
      <CardHeader>
        {/* The whole card opens the task (a stretched link): the buttons and links below stay above it. */}
        <CardTitle className="flex items-center justify-between gap-2"><Link to={`/datasets/${address}/annotate/${task.id}`} className="after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-ring">{task.name}</Link><Badge variant="secondary">{t(`datasets.annotation.tasks.${task.type}.title`)}</Badge></CardTitle>
        <CardDescription className="flex items-center gap-1"><Users className="size-3" />{t('datasets.annotation.api.by', { user: task.createdByUsername, count: progress.data?.annotators ?? 0 })}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <div>
          <div className="h-2 overflow-hidden rounded-full bg-muted"><div className="h-full bg-primary" style={{ width: `${total ? Math.min(100, (mine / total) * 100) : 0}%` }} /></div>
          <p className="mt-1 text-xs text-muted-foreground">{t('datasets.annotation.api.mine', { done: formatCount(mine), total: formatCount(total) })}</p>
        </div>
        {task.status === 'closed' && <Badge variant="outline"><Lock className="size-3" />{t('datasets.annotation.api.status.closed')}</Badge>}
        {task.scale && <p className="text-xs text-muted-foreground">{t('datasets.annotation.api.scaleOf', { min: task.scale.min, max: task.scale.max, unit: task.scale.unit ?? '' })}</p>}
        <div className="flex flex-wrap gap-1">{task.labels.map((l) => <Badge key={l.id} variant="outline" title={l.description}>{l.name}</Badge>)}</div>
        <div className="relative z-10 flex gap-2">
          <Button size="sm" className="flex-1" render={<Link to={`/datasets/${address}/annotate/${task.id}`} />}>{t('datasets.annotation.start')}</Button>
          {task.canEdit && <Button size="sm" variant="outline" onClick={onEdit}><Pencil />{t('datasets.annotation.edit')}</Button>}
          {/* A model proposes an answer per row: the tasks answered row by row. */}
          {(!isElement(task.type) || isProposableImage(task.type) || isProposableTimed(task.type)) && task.canAnnotate && <Button size="sm" variant="outline" onClick={() => setPre(true)}><Sparkles />{t('datasets.annotation.pre.button')}</Button>}
          {task.canEdit && TRAINABLE.includes(task.type) && <Button size="sm" variant="outline" onClick={() => setTrain(true)}><Dumbbell />{t('datasets.annotation.train.button')}</Button>}
        </div>
        {task.canEdit && EXPORTS[task.type] && (
          <p className="relative z-10 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
            {t('datasets.annotation.export.title')}
            {EXPORTS[task.type]!.map((f) => <a key={f} href={`/api/tasks/${task.id}/export?format=${f}`} download className="font-medium text-foreground underline underline-offset-2">{f}</a>)}
          </p>
        )}
        <div className="relative z-10"><ModelsTrainedOnDataset owner={address.split('/')[0]} name={address.split('/')[1]} annotation={task.name} /></div>
        {train && <TrainingDialog task={task} open onOpenChange={(o) => !o && setTrain(false)} />}
        {pre && <ApiPreannotationDialog task={task} open onOpenChange={(o) => !o && setPre(false)} />}
      </CardContent>
    </Card>
  )
}

/** The tasks of annotation of a dataset of the API: read from the server, made and changed by the people who can edit it. */
export function ApiAnnotationTab({ dataset: d }: { dataset: Dataset }) {
  const { t } = useTranslation()
  const address = `${d.owner}/${d.name}`
  const supported = CLASSIFIABLE.includes(d.modality)
  const tasks = useTasks(address, supported)
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<string | null>(null)
  const edited = tasks.data?.find((x) => x.id === editing)

  if (!supported) return <p className="rounded-lg border border-dashed py-10 text-center text-muted-foreground">{t('datasets.annotation.api.notYet', { modality: t(`datasets.modalities.${d.modality}`).toLowerCase() })}</p>
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">{t('datasets.annotation.intro')}</p>
        {d.canEdit && <Button size="sm" onClick={() => setOpen(true)}><Plus />{t('datasets.annotation.new')}</Button>}
      </div>
      {tasks.isError && <ErrorNotice error={tasks.error} />}
      {tasks.isPending && <Skeleton className="h-40 rounded-xl" />}
      {tasks.data?.length === 0 && <p className="rounded-lg border border-dashed py-10 text-center text-muted-foreground">{t('datasets.annotation.empty')}</p>}
      <div className="grid gap-3 sm:grid-cols-2">
        {tasks.data?.map((task) => <TaskCard key={task.id} task={task} address={address} onEdit={() => setEditing(task.id)} />)}
      </div>
      {edited && <EditTaskDialog key={edited.id} task={edited} open onOpenChange={(o) => !o && setEditing(null)} />}
      <NewTaskDialog dataset={address} columns={d.columns} tabular={d.modality === 'tabular'} media={['image', 'audio', 'video', 'timeseries'].includes(d.modality) ? d.modality : undefined} open={open} onOpenChange={setOpen} />
    </div>
  )
}
