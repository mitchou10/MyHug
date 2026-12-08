import { Play } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Badge } from '@/components/ui/badge'
import type { Dataset } from '../../mockData'
import { Files, fileUrl } from './files'
import { hue } from './seed'

const mmss = (s: number) => `${Math.floor(Math.round(s) / 60)}:${String(Math.round(s) % 60).padStart(2, '0')}`

const SHOWN = 8

/** The real videos of a dataset of the API: the first ones, each with the player of the browser. The light copy the system made
 *  is played when there is one, else the file itself; nothing is loaded before the person presses play. */
function ApiVideos({ dataset: d }: { dataset: Dataset }) {
  const { t } = useTranslation()
  return (
    <Files dataset={d} kind="video">
      {(videos) => (
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            {videos.slice(0, SHOWN).map((f) => (
              <figure key={f.path} className="overflow-hidden rounded-lg border">
                <video controls preload="metadata" src={fileUrl(d, f.path, f.prepared ? 'proxy' : 'stream')} aria-label={f.path} className="aspect-video w-full bg-black" />
                <figcaption className="flex items-center justify-between gap-2 px-3 py-2 text-sm">
                  <span className="truncate text-muted-foreground">{f.path}</span>
                  {f.duration_s != null && <Badge variant="secondary">{mmss(f.duration_s)}</Badge>}
                </figcaption>
              </figure>
            ))}
          </div>
          {videos.length > SHOWN && <p className="text-center text-sm text-muted-foreground">{t('datasets.videos.more', { count: videos.length - SHOWN })}</p>}
        </div>
      )}
    </Files>
  )
}

/** Video: 16/9 thumbnails with a play button, the duration and the action label. */
export function VideoViewer({ dataset: d }: { dataset: Dataset }) {
  if (d.fromApi) return <ApiVideos dataset={d} />
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {d.sample.map(([clip, action, duration, fps]) => {
        const a = hue(String(clip))
        return (
          <figure key={String(clip)} className="overflow-hidden rounded-lg border">
            <div className="relative aspect-video" style={{ background: `linear-gradient(135deg, hsl(${a} 45% 35%), hsl(${(a + 80) % 360} 50% 20%))` }}>
              <span className="absolute inset-0 m-auto flex size-12 items-center justify-center rounded-full bg-white/90 text-black"><Play className="size-5" /></span>
              <span className="absolute right-2 bottom-2 rounded bg-black/70 px-1.5 py-0.5 text-xs text-white">{mmss(Number(duration))}</span>
            </div>
            <figcaption className="flex items-center justify-between px-3 py-2 text-sm">
              <span className="truncate text-muted-foreground">{clip} · {fps} fps</span>
              <Badge variant="secondary">{action}</Badge>
            </figcaption>
          </figure>
        )
      })}
    </div>
  )
}
