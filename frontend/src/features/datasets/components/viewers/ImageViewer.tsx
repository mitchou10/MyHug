import { useTranslation } from 'react-i18next'
import { useDatasetFiles } from '../../api/datasets'
import { base } from '../../api/keys'
import type { Dataset } from '../../mockData'
import { hue, seeded } from './seed'

const SHOWN = 24

/** The real images of a dataset of the API: the first ones as thumbnails, each one opened from the storage. The boxes are not
 *  here: they belong to a task, and the annotation space draws them on the image. */
function ApiImages({ dataset: d }: { dataset: Dataset }) {
  const { t } = useTranslation()
  const files = useDatasetFiles(d.owner, d.name)
  if (files.isPending) return <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">{Array.from({ length: 6 }, (_, i) => <div key={i} className="aspect-video animate-pulse rounded-lg bg-muted" />)}</div>
  const images = (files.data ?? []).filter((f) => f.content_type.startsWith('image/')).sort((a, b) => a.path.localeCompare(b.path))
  if (!images.length) return <p className="rounded-lg border border-dashed py-10 text-center text-muted-foreground">{t('datasets.images.none')}</p>
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {images.slice(0, SHOWN).map((f) => (
          <figure key={f.path} className="overflow-hidden rounded-lg border">
            <img src={`${base(d.owner, d.name)}/files/${f.path.split('/').map(encodeURIComponent).join('/')}`} alt={f.path} loading="lazy" className="aspect-video w-full bg-muted object-cover" />
            <figcaption className="truncate px-2 py-1.5 text-xs text-muted-foreground">{f.path}</figcaption>
          </figure>
        ))}
      </div>
      {images.length > SHOWN && <p className="text-center text-sm text-muted-foreground">{t('datasets.images.more', { count: images.length - SHOWN })}</p>}
    </div>
  )
}

/** Image: a grid of thumbnails with their bounding boxes (placeholders here, the real files come from the backend). */
export function ImageViewer({ dataset: d }: { dataset: Dataset }) {
  if (d.fromApi) return <ApiImages dataset={d} />
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
      {d.sample.map(([file, w, h, objects]) => {
        const rnd = seeded(String(file))
        const boxes = Array.from({ length: Number(objects) }, () => ({ x: rnd() * 70, y: rnd() * 70, w: 12 + rnd() * 18, h: 12 + rnd() * 18 }))
        const a = hue(String(file))
        return (
          <figure key={String(file)} className="overflow-hidden rounded-lg border">
            <div className="relative" style={{ aspectRatio: `${w} / ${h}`, background: `linear-gradient(135deg, hsl(${a} 60% 70%), hsl(${(a + 60) % 360} 60% 45%))` }}>
              {boxes.map((b, i) => (
                <span key={i} className="absolute border-2 border-white/90 shadow" style={{ left: `${b.x}%`, top: `${b.y}%`, width: `${b.w}%`, height: `${b.h}%` }} />
              ))}
            </div>
            <figcaption className="flex justify-between px-2 py-1.5 text-xs text-muted-foreground">
              <span className="truncate">{file}</span><span>{w}×{h} · {objects} obj.</span>
            </figcaption>
          </figure>
        )
      })}
    </div>
  )
}
