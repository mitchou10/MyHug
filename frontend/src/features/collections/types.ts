export type ItemType = 'dataset' | 'model'

/** What a collection holds: a dataset or a model, as `owner/name`, and the author's note on why it is there. */
export interface CollectionItem {
  type: ItemType
  ref: string
  note: string
}

export interface Collection {
  id: string
  owner: string
  slug: string
  title: string
  description: string
  visibility: 'public' | 'private'
  updatedAt: string
  canEdit: boolean
  itemsCount: number
  likes: number
  liked: boolean
  /** In order. Only the detail of a collection has them: the list gives how many (`itemsCount`). */
  items: CollectionItem[]
}

export interface CollectionFilters {
  q: string
  sort: 'likes' | 'updated'
  /** Only the collections of this person. */
  owner?: string
  /** Only the collections that hold this dataset or model. */
  holds?: { type: ItemType; ref: string }
  limit?: number
}

export const NO_FILTERS: CollectionFilters = { q: '', sort: 'likes' }
