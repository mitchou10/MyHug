import type { components } from '@/lib/schema'

type S = components['schemas']

export interface WirePage<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export type WireCollection = S['CollectionOut']
export type WireCollectionDetail = S['CollectionDetailOut']
export type WireItem = S['CollectionItemOut']
