import { AUDIO_TASKS, IMAGE_TASKS, TABULAR_TASKS, TEXT_TASKS, TIMESERIES_TASKS, VIDEO_TASKS, type TaskType } from '../datasets/annotation/store'
import type { Modality } from '../datasets/mockData'

/** The tasks of each kind of data: what a model of that kind can do. */
export const TASKS_BY_MODALITY: Record<Modality, TaskType[]> = {
  text: TEXT_TASKS,
  image: IMAGE_TASKS,
  audio: AUDIO_TASKS,
  video: VIDEO_TASKS,
  tabular: TABULAR_TASKS,
  timeseries: TIMESERIES_TASKS,
}

/** The kinds of task the models of a kind of data can declare, besides the ones of its annotation: the ones that compare or write. */
const MORE: Partial<Record<Modality, TaskType[]>> = {
  text: ['text_to_text', 'preference'],
  image: ['image_rating'],
  audio: ['audio_rating'],
  video: ['video_rating'],
  timeseries: ['timeseries_rating'],
}
for (const [modality, more] of Object.entries(MORE) as [Modality, TaskType[]][]) {
  TASKS_BY_MODALITY[modality] = [...TASKS_BY_MODALITY[modality], ...more.filter((k) => !TASKS_BY_MODALITY[modality].includes(k))]
}
