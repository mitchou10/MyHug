import { Plus, Search } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Container } from '@/components/Container'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import type { ApiTaskType } from '@/features/datasets/annotation/api/types'
import { cn } from '@/lib/utils'
import { useAnnotationList } from '../api/annotations'
import { AnnotationCard } from '../components/AnnotationCard'
import { NewAnnotationWizard } from '../components/NewAnnotationWizard'
import { NO_FILTERS, STATUSES, type AnnotationFilters } from '../types'

/** The kinds of task a person can look for, in the order of the dataset's own page. */
const TYPES: ApiTaskType[] = [
  'classification', 'ner', 'qa', 'text_to_text', 'preference', 'row_label', 'regression', 'cell_review', 'column_schema',
  'image_classification', 'image_caption', 'image_vqa', 'image_detection', 'image_segmentation', 'image_polyline', 'image_keypoints', 'image_rating',
  'audio_classification', 'audio_caption', 'audio_segments', 'audio_transcription', 'audio_rating',
  'video_classification', 'video_caption', 'video_segments', 'video_tracking', 'video_rating',
  'timeseries_classification', 'timeseries_caption', 'timeseries_segments', 'timeseries_rating',
]

/** Every task of annotation of every dataset the person can see, where they stand on each, whatever the dataset. */
export function AnnotationsPage() {
  const { t } = useTranslation()
  const [filters, setFilters] = useState<AnnotationFilters>(NO_FILTERS)
  const [creating, setCreating] = useState(false)
  const set = (changes: Partial<AnnotationFilters>) => setFilters((old) => ({ ...old, ...changes }))
  const list = useAnnotationList({ ...filters, q: useDeferredValue(filters.q) })

  return (
    <Container className="max-w-6xl py-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-3xl font-semibold">{t('annotations.title')}</h1>
          <p className="mt-1 text-muted-foreground">{t('annotations.subtitle')}</p>
        </div>
        <Button onClick={() => setCreating(true)}><Plus />{t('annotations.wizard.title')}</Button>
      </div>

      <div className="mt-6 space-y-4">
        <div className="flex flex-wrap gap-3">
          <div className="relative min-w-52 flex-1">
            <Search className="absolute top-2.5 left-2.5 size-4 text-muted-foreground" />
            <Input className="pl-8" aria-label={t('annotations.search')} placeholder={t('annotations.search')} value={filters.q} onChange={(e) => set({ q: e.target.value })} />
          </div>
          <select
            aria-label={t('annotations.type')}
            className="h-9 rounded-lg border bg-background px-2 text-sm"
            value={filters.type ?? ''}
            onChange={(e) => set({ type: (e.target.value || null) as ApiTaskType | null })}
          >
            <option value="">{t('annotations.anyType')}</option>
            {TYPES.map((type) => <option key={type} value={type}>{t(`datasets.annotation.tasks.${type}.title`)}</option>)}
          </select>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant={filters.status === null ? 'default' : 'outline'} className="rounded-full" aria-pressed={filters.status === null} onClick={() => set({ status: null })}>{t('annotations.filter.all')}</Button>
          {STATUSES.map((s) => <Button key={s} size="sm" variant={filters.status === s ? 'default' : 'outline'} className="rounded-full" aria-pressed={filters.status === s} onClick={() => set({ status: filters.status === s ? null : s })}>{t(`annotations.filter.${s}`)}</Button>)}
          <span className="mx-1 h-4 w-px bg-border" />
          <Button size="sm" variant={filters.mine ? 'default' : 'outline'} className="rounded-full" aria-pressed={filters.mine} onClick={() => set({ mine: !filters.mine })}>{t('annotations.mine')}</Button>
          <div className="ml-auto flex gap-1">
            {(['updated', 'progress'] as const).map((s) => <Button key={s} size="sm" variant={filters.sort === s ? 'secondary' : 'ghost'} className={cn(filters.sort === s && 'font-semibold')} onClick={() => set({ sort: s })}>{t(`annotations.sort.${s}`)}</Button>)}
          </div>
        </div>

        {list.isError ? <ErrorNotice error={list.error} /> : list.isLoading ? (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-36 rounded-xl" />)}</div>
        ) : list.items.length ? (
          <>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{list.items.map((entry) => <AnnotationCard key={entry.task.id} entry={entry} />)}</div>
            {list.hasMore && <div className="flex justify-center"><Button variant="outline" disabled={list.loadingMore} onClick={list.loadMore}>{t('models.more', { count: list.total - list.items.length })}</Button></div>}
          </>
        ) : <p className="mt-10 text-center text-muted-foreground">{t('annotations.none')}</p>}
      </div>
      <NewAnnotationWizard open={creating} onOpenChange={setCreating} />
    </Container>
  )
}
