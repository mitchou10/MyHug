/** The keys of the cache, in one place: a change invalidates the keys it touches. */
export interface DatasetFilters {
  q: string
  modality: string | null
  sort: 'downloads' | 'likes' | 'updated'
}

export const NO_FILTERS: DatasetFilters = { q: '', modality: null, sort: 'downloads' }

export const keys = {
  all: ['datasets'] as const,
  lists: ['datasets', 'list'] as const,
  list: (filters: DatasetFilters) => ['datasets', 'list', filters] as const,
  one: (owner: string, name: string) => ['datasets', 'one', owner, name] as const,
  files: (owner: string, name: string) => ['datasets', 'files', owner, name] as const,
  rows: (owner: string, name: string, split: string | null) => ['datasets', 'rows', owner, name, split] as const,
}

export const base = (owner: string, name: string) => `/api/datasets/${encodeURIComponent(owner)}/${encodeURIComponent(name)}`
