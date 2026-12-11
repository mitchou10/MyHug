import { Plus, Search } from 'lucide-react'
import { useDeferredValue, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Container } from '@/components/Container'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { cn } from '@/lib/utils'
import { useDatasetList } from '../api/datasets'
import { NO_FILTERS, type DatasetFilters } from '../api/keys'
import { CreateDatasetDialog } from '../components/CreateDatasetDialog'
import { DatasetCard } from '../components/DatasetCard'
import { MODALITIES } from '../mockData'

const SORTS = [['downloads', 'downloads'], ['likes', 'likes'], ['updated', 'updatedAt']] as const

/** Browse all datasets: search, filter by modality, sort. All of it is done by the server. */
export function DatasetsPage() {
  const { t } = useTranslation()
  const [filters, setFilters] = useState<DatasetFilters>(NO_FILTERS)
  const [creating, setCreating] = useState(false)
  // The search goes to the server once the person stops typing for a moment, not at every key.
  const q = useDeferredValue(filters.q)
  const sent = useMemo(() => ({ ...filters, q }), [filters, q])
  const list = useDatasetList(sent)
  const change = (patch: Partial<DatasetFilters>) => setFilters((old) => ({ ...old, ...patch }))

  return (
    <Container className="max-w-6xl py-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-3xl font-semibold">{t('datasets.title')}</h1>
          <p className="mt-1 text-muted-foreground">{list.isLoading ? t('datasets.loading') : t('datasets.count', { count: list.total })}</p>
        </div>
        <Button onClick={() => setCreating(true)}><Plus />{t('datasets.new')}</Button>
      </div>

      <div className="mt-6 space-y-4">
        <div className="flex flex-wrap gap-3">
          <div className="relative min-w-52 flex-1">
            <Search className="absolute top-2.5 left-2.5 size-4 text-muted-foreground" />
            <Input className="pl-8" placeholder={t('datasets.search')} aria-label={t('datasets.search')} value={filters.q} onChange={(e) => change({ q: e.target.value })} />
          </div>
          <div className="flex gap-1">
            {SORTS.map(([sort, label]) => (
              <Button key={sort} size="sm" variant={filters.sort === sort ? 'secondary' : 'ghost'} aria-pressed={filters.sort === sort} className={cn(filters.sort === sort && 'font-semibold')} onClick={() => change({ sort })}>
                {t(`datasets.sort.${label}`)}
              </Button>
            ))}
          </div>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {MODALITIES.map((m) => (
            <Button key={m} size="sm" variant={filters.modality === m ? 'default' : 'outline'} aria-pressed={filters.modality === m} className="rounded-full" onClick={() => change({ modality: filters.modality === m ? null : m })}>
              {t(`datasets.modalities.${m}`)}
            </Button>
          ))}
        </div>

        {list.isError && <ErrorNotice error={list.error} />}
        {list.isLoading && <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-40 rounded-xl" />)}</div>}
        {!list.isLoading && !list.isError && (list.items.length ? (
          <>
            <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{list.items.map((d) => <DatasetCard key={d.id} dataset={d} />)}</div>
            {list.hasMore && <div className="flex justify-center"><Button variant="outline" disabled={list.loadingMore} onClick={list.loadMore}>{t('datasets.more', { count: list.total - list.items.length })}</Button></div>}
          </>
        ) : (
          <p className="mt-10 text-center text-muted-foreground">{t('datasets.none')}</p>
        ))}
      </div>
      <CreateDatasetDialog open={creating} onOpenChange={setCreating} />
    </Container>
  )
}
