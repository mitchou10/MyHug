import type { WireTask } from '@/features/datasets/annotation/api/wire'

export interface WirePage<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

/**
 * A task of the list of every task: what `GET /api/tasks` gives for each (the task as the dataset's list gives it, and how
 * far people got). Written by hand until the backend has the route and `pnpm generate:api` writes it.
 */
export type WireTaskSummary = WireTask & {
  progress: { total: number; mine_submitted: number; annotators: number }
}
