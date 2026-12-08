import { useTranslation } from 'react-i18next'
import { useDatasetFiles } from '../../api/datasets'
import { base } from '../../api/keys'
import type { Dataset } from '../../mockData'

/** The address of a file of a dataset of the API: the route redirects to a signed address of the storage. */
export const fileUrl = (d: Dataset, path: string, format?: string) =>
  `${base(d.owner, d.name)}/files/${path.split('/').map(encodeURIComponent).join('/')}${format ? `?format=${format}` : ''}`

/** What a viewer of the API shows while it asks for the files, when there is none, and the files themselves otherwise. */
export function Files({ dataset: d, kind, children }: { dataset: Dataset; kind: 'image' | 'audio' | 'video'; children: (files: NonNullable<ReturnType<typeof useDatasetFiles>['data']>) => React.ReactNode }) {
  const { t } = useTranslation()
  const files = useDatasetFiles(d.owner, d.name)
  if (files.isPending) return <div className="grid gap-3 sm:grid-cols-2">{Array.from({ length: 4 }, (_, i) => <div key={i} className="h-24 animate-pulse rounded-lg bg-muted" />)}</div>
  const found = (files.data ?? []).filter((f) => f.content_type.startsWith(`${kind}/`)).sort((a, b) => a.path.localeCompare(b.path))
  if (!found.length) return <p className="rounded-lg border border-dashed py-10 text-center text-muted-foreground">{t(`datasets.${kind}s.none`)}</p>
  return <>{children(found)}</>
}
