import { useState } from 'react'
import { ArrowLeft, Download, FileText, Heart } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import type { Dataset } from '../mockData'
import { Container } from '@/components/Container'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { AddToCollection } from '@/features/collections/components/AddToCollection'
import { InCollections } from '@/features/collections/components/InCollections'
import { ModelsTrainedOnDataset } from '@/features/models/components/ModelsTrainedOnDataset'
import { AnnotationTab } from '../annotation/AnnotationTab'
import { DatasetViewer } from '../components/DatasetViewer'
import { formatCount, formatSize } from '../format'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Skeleton } from '@/components/ui/skeleton'
import { ApiError } from '@/lib/api'
import { useDatasetFiles, useDatasetOrDemo, useDatasetSample, useLikeDataset } from '../api/datasets'
import { Pager } from '../components/Pager'
import { fileUrl } from '../components/viewers/files'

const FILES_PAGE = 20

/** The files of the latest version of a dataset of the API, each one a link that downloads it (the storage answers). */
function ApiFiles({ dataset: d }: { dataset: Dataset }) {
  const { t } = useTranslation()
  const files = useDatasetFiles(d.owner, d.name)
  const [page, setPage] = useState(0)
  if (files.isPending) return <div className="h-24 animate-pulse rounded-lg bg-muted" />
  if (files.isError) return <ErrorNotice error={files.error} />
  const all = files.data ?? []
  const from = Math.min(page, Math.max(0, Math.ceil(all.length / FILES_PAGE) - 1)) * FILES_PAGE
  return (
    <div className="space-y-3">
      <div className="divide-y rounded-lg border">
        {all.slice(from, from + FILES_PAGE).map((f) => (
          <a key={f.path} href={fileUrl(d, f.path)} aria-label={t('datasets.downloadFile', { path: f.path })} className="flex items-center gap-2 px-4 py-2.5 text-sm hover:bg-muted/40">
            <FileText className="size-4 text-muted-foreground" />
            <span className="flex-1 break-all">{f.path}</span>
            <span className="text-muted-foreground">{f.rows != null ? `${t('datasets.filesRows', { count: f.rows })} · ` : ''}{formatSize(f.size_bytes / 1024 ** 2)}</span>
            <Download className="size-4 text-muted-foreground" />
          </a>
        ))}
      </div>
      <Pager total={all.length} pageSize={FILES_PAGE} page={page} onPage={setPage} />
    </div>
  )
}

/** One dataset: card (README), data preview, files. */
export function DatasetDetailPage() {
  const { t } = useTranslation()
  const { owner, name } = useParams()
  const found = useDatasetOrDemo(owner, name)
  const [tab, setTab] = useState('card')
  const rows = useDatasetSample(owner, name, null, 50, !!found.dataset?.fromApi)
  const like = useLikeDataset({ owner: owner ?? '', name: name ?? '' })
  if (found.isLoading) return <Container className="max-w-6xl py-6"><Skeleton className="h-64 rounded-xl" /></Container>
  if (found.failed) return found.error instanceof ApiError && found.error.status === 404 ? <NotFoundPage /> : <Container className="py-6"><ErrorNotice error={found.error} /></Container>
  if (!found.dataset) return <NotFoundPage />
  // A dataset of the API shows its first rows, read from the server; a simulated one keeps its own.
  const d = found.dataset.fromApi && rows.data ? { ...found.dataset, sample: rows.data.sample, columns: rows.data.columns } : found.dataset

  const meta: [string, string][] = [
    [t('datasets.meta.modality'), t(`datasets.modalities.${d.modality}`)],
    [t('datasets.meta.language'), d.language],
    [t('datasets.meta.license'), d.license],
    [t('datasets.meta.rows'), formatCount(d.rows)],
    [t('datasets.meta.size'), formatSize(d.sizeMb)],
    [t('datasets.meta.updated'), d.updatedAt],
  ]

  return (
    <Container className="max-w-6xl py-6">
      <Link to="/datasets" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-4" />{t('datasets.back')}
      </Link>
      <div className="mt-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold break-all">{d.owner}/{d.name}</h1>
          <div className="mt-2 flex flex-wrap gap-1.5">{d.tags.map((tag) => <Badge key={tag} variant="outline">{tag}</Badge>)}</div>
        </div>
        <div className="flex gap-2">
          <AddToCollection type="dataset" reference={`${d.owner}/${d.name}`} />
          <Button variant={d.liked ? 'default' : 'outline'} aria-pressed={d.fromApi ? !!d.liked : undefined} disabled={!d.fromApi || like.isPending} onClick={() => like.mutate(!d.liked)}><Heart />{formatCount(d.likes)}</Button>
          <Button onClick={() => setTab('files')}><Download />{t('datasets.download')}</Button>
        </div>
      </div>

      <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_16rem]">
        <Tabs value={tab} onValueChange={setTab}>
          <TabsList>
            <TabsTrigger value="card">{t('datasets.tabs.card')}</TabsTrigger>
            <TabsTrigger value="preview">{t('datasets.tabs.preview')}</TabsTrigger>
            {(d.modality === 'text' || d.modality === 'tabular' || d.modality === 'image' || d.modality === 'audio' || d.modality === 'video' || d.modality === 'timeseries') && <TabsTrigger value="annotation">{t('datasets.tabs.annotation')}</TabsTrigger>}
            <TabsTrigger value="files">{t('datasets.tabs.files')}</TabsTrigger>
          </TabsList>

          <TabsContent value="card" className="mt-4 space-y-3">
            <p>{d.description}</p>
            <pre className="rounded-lg bg-muted p-4 text-sm whitespace-pre-wrap">{d.card}</pre>
            {d.fromApi && <ModelsTrainedOnDataset owner={d.owner} name={d.name} />}
          </TabsContent>

          <TabsContent value="preview" className="mt-4">
            <DatasetViewer dataset={d} />
          </TabsContent>

          <TabsContent value="annotation" className="mt-4"><AnnotationTab dataset={d} /></TabsContent>

          <TabsContent value="files" className={d.fromApi ? 'mt-4' : 'mt-4 divide-y rounded-lg border'}>
            {d.fromApi ? <ApiFiles dataset={d} /> : d.files.map((f) => (
              <div key={f.path} className="flex items-center gap-2 px-4 py-2.5 text-sm">
                <FileText className="size-4 text-muted-foreground" />
                <span className="flex-1 break-all">{f.path}</span>
                <span className="text-muted-foreground">{f.rows !== undefined ? t('datasets.filesRows', { count: f.rows }) : formatSize(f.sizeMb)}</span>
              </div>
            ))}
          </TabsContent>
        </Tabs>

        <aside className="h-fit space-y-2 rounded-lg border p-4 text-sm">
          {meta.map(([k, v]) => (
            <div key={k} className="flex justify-between gap-2"><span className="text-muted-foreground">{k}</span><span className="font-medium">{v}</span></div>
          ))}
          <InCollections type="dataset" reference={`${d.owner}/${d.name}`} />
        </aside>
      </div>
    </Container>
  )
}
