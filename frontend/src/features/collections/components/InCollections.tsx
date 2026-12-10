import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useCollectionList } from '../api/collections'
import type { ItemType } from '../types'

/** The collections a dataset or a model is in: the server gives the ones the person may see (not the private ones of others). */
export function InCollections({ type, reference }: { type: ItemType; reference: string }) {
  const { t } = useTranslation()
  const list = useCollectionList({ q: '', sort: 'likes', holds: { type, ref: reference }, limit: 5 })
  if (!list.items.length) return null
  return (
    <div className="space-y-1.5 border-t pt-3">
      <h3 className="text-xs font-medium text-muted-foreground">{t('collections.title')}</h3>
      <ul className="space-y-1">{list.items.map((c) => <li key={c.id}><Link className="underline-offset-2 hover:underline" to={`/collections/${c.owner}/${c.slug}`}>{c.title}</Link></li>)}</ul>
    </div>
  )
}
