import type { AnnotationFilters } from '../types'

/** The keys of the cache, in one place. */
export const keys = {
  all: ['annotations'] as const,
  list: (filters: AnnotationFilters) => ['annotations', 'list', filters] as const,
}
