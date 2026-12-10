/**
 * The collections in memory, with the rules of the real API: a private collection is seen by its owner only (a 404
 * for the others), only the owner changes it (403), the address is made from the title, an item is added once, the
 * likes are counted once for each person, the list is filtered, sorted and paged by the server. The screens are
 * tested against it, the real backend against its own tests.
 */
import type { WireCollection, WireCollectionDetail, WireItem, WirePage } from '@/features/collections/api/wire'
import { Reply, type FakeUser } from './fakeFeedbackApi'

const T = '2026-11-01T09:00:00Z'
const fail = (status: number, detail: string) => new Reply(status, { detail })

export interface SeedCollection {
  owner: string
  title: string
  slug?: string
  description?: string
  visibility?: 'public' | 'private'
  items?: { type: 'dataset' | 'model'; ref: string; note?: string }[]
  /** The people who like it (by user id): the count is theirs, plus `likes` for others. */
  likedBy?: string[]
  likes?: number
  updatedAt?: string
}

interface Stored {
  id: string
  owner: string
  slug: string
  title: string
  description: string
  visibility: 'public' | 'private'
  updated_at: string
  items: WireItem[]
  likedBy: Set<string>
  extraLikes: number
}

export interface FakeCollectionsApi {
  handle: (url: string, init?: RequestInit) => Reply | undefined
  collections: Stored[]
}

let counter = 0
const slugify = (title: string) => title.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'collection'
const renumber = (items: WireItem[]) => items.forEach((item, i) => (item.position = i))

export function createFakeCollectionsApi(user: FakeUser | null, seed: SeedCollection[] = []): FakeCollectionsApi {
  const collections: Stored[] = seed.map((s) => ({
    id: `collection-${++counter}`, owner: s.owner, slug: s.slug ?? slugify(s.title), title: s.title, description: s.description ?? '', visibility: s.visibility ?? 'public',
    updated_at: s.updatedAt ?? T, likedBy: new Set(s.likedBy ?? []), extraLikes: s.likes ?? 0,
    items: (s.items ?? []).map((item, position) => ({ type: item.type, ref: item.ref, note: item.note ?? '', position, added_at: T })),
  }))
  const readable = (c: Stored) => c.visibility === 'public' || c.owner === user?.username
  const find = (owner: string, slug: string) => collections.find((c) => c.owner === owner && c.slug === slug && readable(c))
  const touch = (c: Stored) => { c.updated_at = new Date().toISOString() }

  const out = (c: Stored): WireCollection => ({
    id: c.id, owner: c.owner, slug: c.slug, title: c.title, description: c.description, visibility: c.visibility, created_by_username: c.owner,
    created_at: T, updated_at: c.updated_at, can_edit: c.owner === user?.username, items_count: c.items.length,
    likes: c.likedBy.size + c.extraLikes, liked_by_me: !!user && c.likedBy.has(user.user_id),
  })
  const detail = (c: Stored): WireCollectionDetail => ({ ...out(c), items: c.items })

  function handle(url: string, init: RequestInit = {}): Reply | undefined {
    const method = (init.method ?? 'GET').toUpperCase()
    const [path, query = ''] = url.split('?')
    if (!path.startsWith('/api/collections')) return undefined
    if (!user) return fail(401, 'Not authenticated')
    const body = () => JSON.parse(String(init.body)) as Record<string, any> // eslint-disable-line @typescript-eslint/no-explicit-any

    if (path === '/api/collections') {
      if (method === 'POST') {
        const input = body()
        const base = slugify(input.title)
        let slug = base
        for (let n = 2; collections.some((c) => c.owner === user.username && c.slug === slug); n++) slug = `${base}-${n}`
        const c: Stored = { id: `collection-${++counter}`, owner: user.username, slug, title: String(input.title).trim(), description: String(input.description ?? '').trim(), visibility: input.visibility ?? 'public', updated_at: new Date().toISOString(), items: [], likedBy: new Set(), extraLikes: 0 }
        collections.unshift(c)
        return new Reply(201, out(c))
      }
      const params = new URLSearchParams(query)
      const q = params.get('q')?.trim().toLowerCase()
      const holds = params.get('holds')
      const found = collections
        .filter(readable)
        .filter((c) => !params.get('owner') || c.owner === params.get('owner'))
        .filter((c) => !q || `${c.owner}/${c.slug} ${c.title} ${c.description}`.toLowerCase().includes(q))
        .filter((c) => !holds || c.items.some((i) => `${i.type}:${i.ref}` === holds))
        .sort((a, b) => (params.get('sort') === 'likes' ? out(b).likes - out(a).likes : 0) || b.updated_at.localeCompare(a.updated_at))
      const limit = Number(params.get('limit') ?? 12)
      const offset = Number(params.get('offset') ?? 0)
      const page: WirePage<WireCollection> = { items: found.slice(offset, offset + limit).map(out), total: found.length, limit, offset }
      return new Reply(200, page)
    }

    const match = path.match(/^\/api\/collections\/([^/]+)\/([^/]+)(\/like|\/items(?:\/(dataset|model)\/([^/]+\/[^/]+))?)?$/)
    if (!match) return new Reply(404)
    const [, owner, slug, sub = '', type, ref] = match.map((m) => (m ? decodeURIComponent(m) : m)) as string[]
    const c = find(owner, slug)
    if (!c) return fail(404, 'Collection not found')
    const mine = c.owner === user.username

    if (sub === '') {
      if (method === 'GET') return new Reply(200, detail(c))
      if (!mine) return fail(403, 'Only its owner changes a collection')
      if (method === 'DELETE') { collections.splice(collections.indexOf(c), 1); return new Reply(204) }
      if (method === 'PATCH') { Object.assign(c, body()); touch(c); return new Reply(200, out(c)) }
    }
    if (sub === '/like') {
      if (method === 'PUT') c.likedBy.add(user.user_id)
      else c.likedBy.delete(user.user_id)
      return new Reply(200, { liked: c.likedBy.has(user.user_id), likes: out(c).likes })
    }
    if (!mine) return fail(403, 'Only its owner changes a collection')
    if (sub === '/items' && method === 'POST') {
      const input = body()
      if (c.items.some((i) => i.type === input.type && i.ref === input.ref)) return fail(409, 'Already in the collection')
      const item: WireItem = { type: input.type, ref: String(input.ref).toLowerCase(), note: input.note ?? '', position: c.items.length, added_at: T }
      c.items.push(item)
      touch(c)
      return new Reply(201, item)
    }
    const item = c.items.find((i) => i.type === type && i.ref === ref)
    if (sub.startsWith('/items/') && !item) return fail(404, 'Not in the collection')
    if (item && method === 'DELETE') { c.items.splice(c.items.indexOf(item), 1); renumber(c.items); touch(c); return new Reply(204) }
    if (item && method === 'PATCH') {
      const changes = body()
      if (changes.note !== undefined) item.note = changes.note ?? ''
      if (changes.position != null) { c.items.splice(c.items.indexOf(item), 1); c.items.splice(changes.position, 0, item); renumber(c.items) }
      touch(c)
      return new Reply(200, item)
    }
    return new Reply(405)
  }

  return { handle, collections }
}
