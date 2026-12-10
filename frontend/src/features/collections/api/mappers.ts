import type { Collection, CollectionItem } from '../types'
import type { WireCollection, WireCollectionDetail, WireItem } from './wire'

const toItem = (i: WireItem): CollectionItem => ({ type: i.type, ref: i.ref, note: i.note })

export const toCollection = (c: WireCollection | WireCollectionDetail): Collection => ({
  id: c.id,
  owner: c.owner,
  slug: c.slug,
  title: c.title,
  description: c.description,
  visibility: c.visibility,
  updatedAt: c.updated_at.slice(0, 10),
  canEdit: c.can_edit,
  itemsCount: c.items_count,
  likes: c.likes,
  liked: c.liked_by_me,
  items: 'items' in c ? (c.items ?? []).map(toItem) : [],
})
