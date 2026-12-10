import type { CollectionFilters } from '../types'

/** The keys of the cache, in one place: a change invalidates the keys it touches. */
export const keys = {
  all: ['collections'] as const,
  lists: ['collections', 'list'] as const,
  list: (filters: CollectionFilters) => ['collections', 'list', filters] as const,
  one: (owner: string, slug: string) => ['collections', 'one', owner, slug] as const,
}

export const base = (owner: string, slug: string) => `/api/collections/${encodeURIComponent(owner)}/${encodeURIComponent(slug)}`
