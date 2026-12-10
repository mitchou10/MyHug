import { Plus, Search } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { useCurrentUser } from '@/auth/AuthProvider'
import { Container } from '@/components/Container'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { useCollectionList } from '../api/collections'
import { CollectionCard } from '../components/CollectionCard'
import { NewCollectionDialog } from '../components/NewCollectionDialog'
import type { CollectionFilters } from '../types'

/** Browse the collections: those of everybody, or only yours. The search and the order are the server's. */
export function CollectionsPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { user } = useCurrentUser()
  const [query, setQuery] = useState('')
  const [mine, setMine] = useState(false)
  const [sort, setSort] = useState<CollectionFilters['sort']>('likes')
  const [creating, setCreating] = useState(false)
  const list = useCollectionList({ q: useDeferredValue(query), sort, owner: mine ? user?.username : undefined })

  return (
    <Container className="max-w-6xl py-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-3xl font-semibold">{t('collections.title')}</h1>
          <p className="mt-1 text-muted-foreground">{t('collections.subtitle')}</p>
        </div>
        <Button onClick={() => setCreating(true)}><Plus />{t('collections.new')}</Button>
      </div>
      <div className="mt-6 space-y-4">
        <div className="flex flex-wrap gap-3">
          <div className="relative min-w-52 flex-1">
            <Search className="absolute top-2.5 left-2.5 size-4 text-muted-foreground" />
            <Input className="pl-8" placeholder={t('collections.search')} value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
          <div className="flex gap-1">
            <Button size="sm" variant={mine ? 'default' : 'outline'} className="rounded-full" onClick={() => setMine(!mine)}>{t('collections.mine')}</Button>
            {(['likes', 'updated'] as const).map((s) => <Button key={s} size="sm" variant={sort === s ? 'secondary' : 'ghost'} className={cn(sort === s && 'font-semibold')} onClick={() => setSort(s)}>{t(`collections.sort.${s}`)}</Button>)}
          </div>
        </div>
        {list.items.length ? (
          <>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{list.items.map((c) => <CollectionCard key={c.id} collection={c} />)}</div>
            {list.hasMore && <div className="flex justify-center"><Button variant="outline" disabled={list.loadingMore} onClick={list.loadMore}>{t('models.more', { count: list.total - list.items.length })}</Button></div>}
          </>
        ) : list.isLoading ? null : <p className="mt-10 text-center text-muted-foreground">{t('collections.none')}</p>}
      </div>
      {creating && <NewCollectionDialog open onOpenChange={(o) => !o && setCreating(false)} onCreated={(c) => navigate(`/collections/${c.owner}/${c.slug}`)} />}
    </Container>
  )
}
