import type { components } from '@/lib/schema'

export interface WirePage<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

/** A task of `GET /api/tasks`: the task as the dataset's list gives it, and how far people got. */
export type WireTaskSummary = components['schemas']['TaskSummaryOut']
