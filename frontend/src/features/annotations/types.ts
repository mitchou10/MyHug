import type { ApiTask, ApiTaskType } from '@/features/datasets/annotation/api/types'

/** Where a task stands for the person who looks: a closed task takes no more answers, the others go from "to do" to "done". */
export type AnnotationStatus = 'todo' | 'doing' | 'done' | 'closed'
export const STATUSES: AnnotationStatus[] = ['todo', 'doing', 'done', 'closed']

export interface AnnotationFilters {
  q: string
  status: AnnotationStatus | null
  type: ApiTaskType | null
  /** Only the tasks of this dataset (`owner/name`). */
  dataset?: string
  /** Only the tasks I made. */
  mine: boolean
  sort: 'updated' | 'progress'
}

export const NO_FILTERS: AnnotationFilters = { q: '', status: null, type: null, mine: false, sort: 'updated' }

/** A task with how far the person and the others got on it. */
export interface AnnotationEntry {
  task: ApiTask
  /** Rows in the latest version of the dataset. */
  total: number
  /** Rows the person answered and submitted. */
  mineSubmitted: number
  annotators: number
  status: AnnotationStatus
}

/** The rule the server follows too, to filter by status: closed first, then nothing answered, everything answered, in between. */
export function statusOf(task: Pick<ApiTask, 'status'>, total: number, mineSubmitted: number): AnnotationStatus {
  if (task.status === 'closed') return 'closed'
  if (mineSubmitted <= 0) return 'todo'
  return total > 0 && mineSubmitted >= total ? 'done' : 'doing'
}
