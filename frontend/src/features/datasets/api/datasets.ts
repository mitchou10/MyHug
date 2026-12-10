import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from '@/lib/api'
import { getDataset, type Dataset } from '../mockData'
import { base, keys, type DatasetFilters } from './keys'
import { toDataset, toSample } from './mappers'
import type { WireDataset, WireDatasetFile, WireDatasetRows, WireDatasetSummary, WirePage } from './wire'

export const PAGE_SIZE = 12

function address(filters: DatasetFilters, offset: number) {
  const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset), sort: filters.sort })
  if (filters.q.trim()) params.set('q', filters.q.trim())
  if (filters.modality) params.set('modality', filters.modality)
  return `/api/datasets?${params}`
}

/** The datasets I can see, a page at a time: `loadMore` adds the next one. The filters are the server's. */
export function useDatasetList(filters: DatasetFilters) {
  const query = useInfiniteQuery({
    queryKey: keys.list(filters),
    queryFn: ({ pageParam }) => api<WirePage<WireDatasetSummary>>(address(filters, pageParam)),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.offset + last.items.length < last.total ? last.offset + last.limit : undefined),
  })
  return {
    items: query.data?.pages.flatMap((page) => page.items.map(toDataset)) ?? [],
    total: query.data?.pages[0]?.total ?? 0,
    isLoading: query.isPending,
    isError: query.isError,
    error: query.error,
    hasMore: query.hasNextPage,
    loadMore: () => void query.fetchNextPage(),
    loadingMore: query.isFetchingNextPage,
  }
}

/** One dataset. A private one that is not mine fails with a 404, like one that does not exist. */
export function useDataset(owner: string | undefined, name: string | undefined) {
  return useQuery({
    queryKey: keys.one(owner ?? '', name ?? ''),
    queryFn: async (): Promise<Dataset> => toDataset(await api<WireDataset>(base(owner!, name!))),
    enabled: !!owner && !!name,
    retry: false,
  })
}

/** Like or unlike: the count and the heart come back from the server, so they are never guessed. */
export function useLikeDataset(dataset: Pick<Dataset, 'owner' | 'name'>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (like: boolean) => api<{ liked: boolean; likes: number }>(`${base(dataset.owner, dataset.name)}/like`, { method: like ? 'PUT' : 'DELETE' }),
    onSuccess: (answer) => {
      client.setQueryData(keys.one(dataset.owner, dataset.name), (old: Dataset | undefined) => old && { ...old, ...answer })
      void client.invalidateQueries({ queryKey: keys.lists })
    },
  })
}

/** The files of the latest version of a dataset (a private one that is not mine fails with a 404). */
export function useDatasetFiles(owner: string | undefined, name: string | undefined, enabled = true) {
  return useQuery({
    queryKey: keys.files(owner ?? '', name ?? ''),
    queryFn: () => api<WireDatasetFile[]>(`${base(owner!, name!)}/files`),
    enabled: !!owner && !!name && enabled,
    retry: false,
  })
}

/** The first rows of a split (the one `train` if there is one), as the preview shows them. */
export function useDatasetSample(owner: string | undefined, name: string | undefined, split: string | null = null, limit = 50, enabled = true) {
  return useQuery({
    queryKey: [...keys.rows(owner ?? '', name ?? '', split), limit],
    queryFn: async () => {
      const params = new URLSearchParams({ limit: String(limit) })
      if (split) params.set('split', split)
      const rows = await api<WireDatasetRows>(`${base(owner!, name!)}/rows?${params}`)
      return { sample: toSample(rows), columns: rows.columns.map((c) => c.name), splits: rows.splits, total: rows.total }
    },
    enabled: !!owner && !!name && enabled,
    retry: false,
  })
}

/**
 * A dataset of the API, or else one of the simulated ones: the annotation of images, sounds, videos and series still runs on
 * them (each has its own issue), so their address keeps working. Only a 404 falls back; any other failure is shown.
 */
export function useDatasetOrDemo(owner: string | undefined, name: string | undefined) {
  const query = useDataset(owner, name)
  const missing = query.error instanceof ApiError && query.error.status === 404
  const demo = missing ? getDataset(owner, name) : undefined
  return { dataset: query.data ?? demo, isLoading: query.isPending, failed: query.isError && !demo, error: query.error }
}
