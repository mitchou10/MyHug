import type { components } from '@/lib/schema'

/** The shapes the backend sends (snake_case): generated from its OpenAPI schema (`pnpm generate:api`). Only the mappers read them. */
type S = components['schemas']

export interface WirePage<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export type WireDatasetSummary = S['DatasetSummaryOut']
export type WireDataset = S['DatasetOut']
export type WireDatasetRows = S['app__schemas__dataset__RowsOut']
export type WireDatasetFile = S['FileOut']
