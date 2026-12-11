import { useParams } from 'react-router'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { Skeleton } from '@/components/ui/skeleton'
import { Container } from '@/components/Container'
import { useDatasetOrDemo } from '../api/datasets'
import { useTask } from './api/tasks'
import { ClassificationWorkspace } from './ClassificationWorkspace'
import { ExtractionWorkspace } from './ExtractionWorkspace'
import { ColumnsWorkspace } from './ColumnsWorkspace'
import { TableWorkspace } from './TableWorkspace'
import { isColumnar, isElement, isPreference, isTabular, isWriting } from './api/types'
import { PreferenceWorkspace } from './preference/PreferenceWorkspace'
import { TextToTextWorkspace } from './text-to-text/TextToTextWorkspace'
import { ImageAnswerWorkspace } from './ImageAnswerWorkspace'
import { AnnotationWorkspace } from './AnnotationWorkspace'
import { AudioWorkspace } from './AudioWorkspace'
import { VideoWorkspace } from './VideoWorkspace'
import { ImageWorkspace } from './ImageWorkspace'
import { TrackingWorkspace } from './TrackingWorkspace'
import { TimeSeriesWorkspace } from './TimeSeriesWorkspace'
import { TabularWorkspace } from './TabularWorkspace'
import { useAnnotations } from './store'

/** Picks the workspace that fits the task: a text at a time, or a grid for a table. */
export function AnnotationRoute() {
  const { owner, name, projectId } = useParams()
  const found = useDatasetOrDemo(owner, name)
  const d = found.dataset
  const apiTask = useTask(projectId, !!d?.fromApi)
  const project = useAnnotations().projects.find((p) => p.id === projectId)
  if (found.isLoading || (d?.fromApi && apiTask.isPending)) return <Container className="max-w-4xl py-6"><Skeleton className="h-64 rounded-xl" /></Container>
  // A task of the API (classification, entities or questions on a text): it reads and writes the server. The other kinds still run on the simulation.
  if (d?.fromApi && apiTask.data) {
    const task = apiTask.data
    if (isColumnar(task.type)) return <ColumnsWorkspace owner={d.owner} name={d.name} task={task} />
    if (isElement(task.type)) return <ImageAnswerWorkspace owner={d.owner} name={d.name} task={task} />
    if (isPreference(task.type)) return <PreferenceWorkspace owner={d.owner} name={d.name} task={task} />
    if (isWriting(task.type)) return <TextToTextWorkspace owner={d.owner} name={d.name} task={task} />
    if (isTabular(task.type)) return <TableWorkspace owner={d.owner} name={d.name} task={task} />
    return task.type === 'classification'
      ? <ClassificationWorkspace owner={d.owner} name={d.name} task={task} />
      : <ExtractionWorkspace owner={d.owner} name={d.name} task={task} />
  }
  if (!d || !project) return <NotFoundPage />
  if (d.modality === 'timeseries') return <TimeSeriesWorkspace dataset={d} project={project} />
  if (d.modality === 'video') return project.task === 'video_tracking' ? <TrackingWorkspace dataset={d} project={project} /> : <VideoWorkspace dataset={d} project={project} />
  if (d.modality === 'audio') return <AudioWorkspace dataset={d} project={project} />
  if (d.modality === 'image') return <ImageWorkspace dataset={d} project={project} />
  return d.modality === 'tabular' ? <TabularWorkspace dataset={d} project={project} /> : <AnnotationWorkspace />
}
