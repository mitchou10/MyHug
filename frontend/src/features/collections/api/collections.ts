import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { Collection, CollectionFilters, ItemType } from '../types'
import { base, keys } from './keys'
import { toCollection } from './mappers'
import type { WireCollection, WireCollectionDetail, WireItem, WirePage } from './wire'

export const PAGE_SIZE = 12

function address(filters: CollectionFilters, offset: number) {
  const limit = filters.limit ?? PAGE_SIZE
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset), sort: filters.sort })
  if (filters.q.trim()) params.set('q', filters.q.trim())
  if (filters.owner) params.set('owner', filters.owner)
  if (filters.holds) params.set('holds', `${filters.holds.type}:${filters.holds.ref}`)
  return `/api/collections?${params}`
}

/** The collections I can see (the public ones and mine), a page at a time: `loadMore` adds the next one. */
export function useCollectionList(filters: CollectionFilters, enabled = true) {
  const query = useInfiniteQuery({
    queryKey: keys.list(filters),
    queryFn: ({ pageParam }) => api<WirePage<WireCollection>>(address(filters, pageParam)),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.offset + last.items.length < last.total ? last.offset + last.limit : undefined),
    enabled,
  })
  return {
    items: query.data?.pages.flatMap((page) => page.items.map(toCollection)) ?? [],
    total: query.data?.pages[0]?.total ?? 0,
    isLoading: query.isPending && enabled,
    isError: query.isError,
    hasMore: query.hasNextPage,
    loadMore: () => void query.fetchNextPage(),
    loadingMore: query.isFetchingNextPage,
  }
}

/** One collection, with what it holds. A private one that is not mine fails with a 404, like one that does not exist. */
export function useCollection(owner: string | undefined, slug: string | undefined) {
  return useQuery({
    queryKey: keys.one(owner ?? '', slug ?? ''),
    queryFn: async () => toCollection(await api<WireCollectionDetail>(base(owner!, slug!))),
    enabled: !!owner && !!slug,
    retry: false,
  })
}

export interface NewCollection {
  title: string
  description: string
  visibility: 'public' | 'private'
  /** A dataset or a model to put in it from the start. */
  item?: { type: ItemType; ref: string }
}

export function useCreateCollection() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({ item, ...input }: NewCollection): Promise<Collection> => {
      const made = await api<WireCollection>('/api/collections', { method: 'POST', json: input })
      if (item) await api<WireItem>(`${base(made.owner, made.slug)}/items`, { method: 'POST', json: item })
      return toCollection(made)
    },
    onSuccess: () => client.invalidateQueries({ queryKey: keys.all }),
  })
}

/** What every change of a collection does after it: what it shows is asked again, never guessed. */
function useRefresh(collection: Pick<Collection, 'owner' | 'slug'>) {
  const client = useQueryClient()
  return () => client.invalidateQueries({ queryKey: keys.all }).then(() => client.invalidateQueries({ queryKey: keys.one(collection.owner, collection.slug) }))
}

/** Changes the title, the description or the visibility. The address stays: a link to the collection keeps working. */
export function useUpdateCollection(collection: Pick<Collection, 'owner' | 'slug'> | undefined) {
  const refresh = useRefresh(collection ?? { owner: '', slug: '' })
  return useMutation({
    mutationFn: (changes: Partial<Pick<Collection, 'title' | 'description' | 'visibility'>>) => {
      if (!collection) throw new Error('No collection to change')
      return api<WireCollection>(base(collection.owner, collection.slug), { method: 'PATCH', json: changes })
    },
    onSuccess: refresh,
  })
}

export function useDeleteCollection(collection: Collection) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>(base(collection.owner, collection.slug), { method: 'DELETE' }),
    onSuccess: () => {
      client.removeQueries({ queryKey: keys.one(collection.owner, collection.slug) })
      return client.invalidateQueries({ queryKey: keys.all })
    },
  })
}

/** Like or unlike: the count and the heart come back from the server, so they are never guessed. */
export function useLikeCollection(collection: Collection) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (like: boolean) => api<{ liked: boolean; likes: number }>(`${base(collection.owner, collection.slug)}/like`, { method: like ? 'PUT' : 'DELETE' }),
    onSuccess: (answer) => {
      client.setQueryData(keys.one(collection.owner, collection.slug), (old: Collection | undefined) => old && { ...old, likes: answer.likes, liked: answer.liked })
      void client.invalidateQueries({ queryKey: keys.lists })
    },
  })
}

// ---- the items of a collection (its owner only)

const itemPath = (c: Pick<Collection, 'owner' | 'slug'>, type: ItemType, ref: string) => `${base(c.owner, c.slug)}/items/${type}/${ref.split('/').map(encodeURIComponent).join('/')}`

export function useAddItem(collection: Pick<Collection, 'owner' | 'slug'>) {
  const refresh = useRefresh(collection)
  return useMutation({
    mutationFn: (item: { type: ItemType; ref: string }) => api<WireItem>(`${base(collection.owner, collection.slug)}/items`, { method: 'POST', json: item }),
    onSuccess: refresh,
  })
}

export function useRemoveItem(collection: Pick<Collection, 'owner' | 'slug'>) {
  const refresh = useRefresh(collection)
  return useMutation({
    mutationFn: ({ type, ref }: { type: ItemType; ref: string }) => api<void>(itemPath(collection, type, ref), { method: 'DELETE' }),
    onSuccess: refresh,
  })
}

export function useChangeItem(collection: Pick<Collection, 'owner' | 'slug'>) {
  const refresh = useRefresh(collection)
  return useMutation({
    mutationFn: ({ type, ref, ...changes }: { type: ItemType; ref: string; note?: string; position?: number }) => api<WireItem>(itemPath(collection, type, ref), { method: 'PATCH', json: changes }),
    onSuccess: refresh,
  })
}
