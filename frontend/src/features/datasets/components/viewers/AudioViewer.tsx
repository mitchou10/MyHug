import { Pause, Play } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useTranslation } from 'react-i18next'
import type { Dataset } from '../../mockData'
import { Files, fileUrl } from './files'
import { seeded } from './seed'

function Waveform({ id, active }: { id: string; active: boolean }) {
  const rnd = seeded(id)
  return (
    <div className="flex h-10 flex-1 items-center gap-px">
      {Array.from({ length: 70 }, (_, i) => (
        <span key={i} className={cn('w-full rounded-full', active ? 'bg-primary' : 'bg-muted-foreground/40')} style={{ height: `${15 + Math.sin(i / 6) ** 2 * 40 + rnd() * 45}%` }} />
      ))}
    </div>
  )
}

const SHOWN = 20

/** The real sounds of a dataset of the API: the first ones, each with the player of the browser (read from the storage when played). */
function ApiAudio({ dataset: d }: { dataset: Dataset }) {
  const { t } = useTranslation()
  return (
    <Files dataset={d} kind="audio">
      {(sounds) => (
        <div className="space-y-3">
          <div className="divide-y rounded-lg border">
            {sounds.slice(0, SHOWN).map((f) => (
              <div key={f.path} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <div className="w-48 min-w-0 text-sm"><div className="truncate font-medium">{f.path}</div>{f.duration_s != null && <div className="text-xs text-muted-foreground">{f.duration_s.toFixed(1)} s</div>}</div>
                <audio controls preload="none" src={fileUrl(d, f.path, 'stream')} aria-label={f.path} className="h-10 min-w-0 flex-1" />
              </div>
            ))}
          </div>
          {sounds.length > SHOWN && <p className="text-center text-sm text-muted-foreground">{t('datasets.audios.more', { count: sounds.length - SHOWN })}</p>}
        </div>
      )}
    </Files>
  )
}

/** Audio: one row per clip with a player (play button + waveform), its label and its duration. */
export function AudioViewer({ dataset: d }: { dataset: Dataset }) {
  const [playing, setPlaying] = useState<string | null>(null)
  if (d.fromApi) return <ApiAudio dataset={d} />
  return (
    <div className="divide-y rounded-lg border">
      {d.sample.map(([file, label, duration]) => {
        const id = String(file)
        const on = playing === id
        return (
          <div key={id} className="flex items-center gap-3 px-4 py-3">
            <Button size="icon" variant={on ? 'default' : 'outline'} onClick={() => setPlaying(on ? null : id)} aria-label={on ? 'Pause' : 'Play'}>
              {on ? <Pause /> : <Play />}
            </Button>
            <Waveform id={id} active={on} />
            <div className="w-40 text-right text-sm">
              <div className="truncate font-medium">{label}</div>
              <div className="text-xs text-muted-foreground">{id} · {duration}s</div>
            </div>
          </div>
        )
      })}
    </div>
  )
}
