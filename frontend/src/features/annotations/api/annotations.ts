import { useInfiniteQuery } from '@tanstack/react-query'
import { toTask } from '@/features/datasets/annotation/api/mappers'
import { api } from '@/lib/api'
import { statusOf, type AnnotationEntry, type AnnotationFilters } from '../types'
import { keys } from './keys'
import type { WirePage, WireTaskSummary } from './wire'

export const PAGE_SIZE = 12

function address(filters: AnnotationFilters, offset: number) {
  const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset), sort: filters.sort })
  if (filters.q.trim()) params.set('q', filters.q.trim())
  if (filters.status) params.set('status', filters.status)
  if (filters.type) params.set('type', filters.type)
  if (filters.dataset) params.set('dataset', filters.dataset)
  if (filters.mine) params.set('mine', 'true')
  return `/api/tasks?${params}`
}

const toEntry = (wire: WireTaskSummary): AnnotationEntry => {
  const task = toTask(wire)
  const { total, mine_submitted: mineSubmitted, annotators } = wire.progress
  return { task, total, mineSubmitted, annotators, status: statusOf(task, total, mineSubmitted) }
}

/** The tasks of annotation of every dataset I can see, a page at a time. The search, the filters and the order are the server's. */
export function useAnnotationList(filters: AnnotationFilters) {
  const query = useInfiniteQuery({
    queryKey: keys.list(filters),
    queryFn: ({ pageParam }) => api<WirePage<WireTaskSummary>>(address(filters, pageParam)),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.offset + last.items.length < last.total ? last.offset + last.limit : undefined),
  })
  return {
    items: query.data?.pages.flatMap((page) => page.items.map(toEntry)) ?? [],
    total: query.data?.pages[0]?.total ?? 0,
    isLoading: query.isPending,
    isError: query.isError,
    error: query.error,
    hasMore: query.hasNextPage,
    loadMore: () => void query.fetchNextPage(),
    loadingMore: query.isFetchingNextPage,
  }
}
