import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '@/components/ui/button'
import { useDatasetFiles } from '../../api/datasets'
import { base } from '../../api/keys'
import type { Dataset } from '../../mockData'

/** The address of a file of a dataset of the API: the route redirects to a signed address of the storage. */
export const fileUrl = (d: Dataset, path: string, format?: string) =>
  `${base(d.owner, d.name)}/files/${path.split('/').map(encodeURIComponent).join('/')}${format ? `?format=${format}` : ''}`

type ApiFile = NonNullable<ReturnType<typeof useDatasetFiles>['data']>[number]

/** What a viewer of the API shows while it asks for the files, when there is none, and a page of the files otherwise, with
 *  the buttons that turn the pages. */
export function Files({ dataset: d, kind, pageSize, children }: { dataset: Dataset; kind: 'image' | 'audio' | 'video'; pageSize: number; children: (page: ApiFile[]) => React.ReactNode }) {
  const { t } = useTranslation()
  const files = useDatasetFiles(d.owner, d.name)
  const [page, setPage] = useState(0)
  if (files.isPending) return <div className="grid gap-3 sm:grid-cols-2">{Array.from({ length: 4 }, (_, i) => <div key={i} className="h-24 animate-pulse rounded-lg bg-muted" />)}</div>
  const found = (files.data ?? []).filter((f) => f.content_type.startsWith(`${kind}/`)).sort((a, b) => a.path.localeCompare(b.path))
  if (!found.length) return <p className="rounded-lg border border-dashed py-10 text-center text-muted-foreground">{t(`datasets.${kind}s.none`)}</p>
  const pages = Math.ceil(found.length / pageSize)
  const current = Math.min(page, pages - 1)
  const from = current * pageSize
  return (
    <div className="space-y-3">
      {children(found.slice(from, from + pageSize))}
      {pages > 1 && (
        <div className="flex items-center justify-between text-sm text-muted-foreground">
          <span>{t('datasets.pager.shown', { from: from + 1, to: Math.min(found.length, from + pageSize), total: found.length })}</span>
          <div className="flex items-center gap-1">
            <Button size="icon" variant="outline" disabled={current === 0} onClick={() => setPage(current - 1)} aria-label={t('datasets.pager.prev')}><ChevronLeft /></Button>
            <span className="px-2">{current + 1} / {pages}</span>
            <Button size="icon" variant="outline" disabled={current >= pages - 1} onClick={() => setPage(current + 1)} aria-label={t('datasets.pager.next')}><ChevronRight /></Button>
          </div>
        </div>
      )}
    </div>
  )
}
