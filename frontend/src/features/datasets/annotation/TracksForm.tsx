import { Plus, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import type { ApiTrack } from './api/types'
import { Footer, Picture, useAnswer } from './imageParts'
import type { RowFormProps } from './TaskShell'

interface KeyDraft { key: number; t: string; box: string[]; outside: boolean }
interface TrackDraft { key: number; labelId: string; keyframes: KeyDraft[] }
let draftKey = 0
const keyOf = (k?: ApiTrack['keyframes'][number]): KeyDraft => ({ key: ++draftKey, t: k ? String(k.t) : '', box: k ? k.box.map(String) : ['', '', '', ''], outside: k?.outside ?? false })
const trackOf = (x?: ApiTrack): TrackDraft => ({ key: ++draftKey, labelId: x?.labelId ?? '', keyframes: x ? x.keyframes.map(keyOf) : [keyOf()] })
const CORNERS = ['x1', 'y1', 'x2', 'y2'] as const
const SELECT = 'h-9 rounded-md border bg-background px-2 text-sm disabled:opacity-50'

const numbers = (k: KeyDraft) => ({ t: Number(k.t), box: k.box.map(Number) })
/** A keyframe the server will take: a time from 0, a box inside the frame whose first corner is before the second. */
const keyValid = (k: KeyDraft) => {
  const { t, box } = numbers(k)
  const [x1, y1, x2, y2] = box
  return k.t.trim() !== '' && k.box.every((v) => v.trim() !== '') && t >= 0 && box.every((v) => v >= 0 && v <= 1) && x1 < x2 && y1 < y2
}
const trackValid = (x: TrackDraft) =>
  x.labelId !== '' && x.keyframes.every(keyValid) && x.keyframes.some((k) => !k.outside) && new Set(x.keyframes.map((k) => Number(k.t))).size === x.keyframes.length

/** Tracking: the objects followed through a video, each with a label and the keyframes of its box (the server works out the box between two of them). */
export function TracksForm(props: RowFormProps) {
  const { t } = useTranslation()
  const { task, row } = props
  const [drafts, setDrafts] = useState<TrackDraft[]>((row.mine ?? row.proposal?.answer)?.tracks.map(trackOf) ?? [])
  const ready = drafts.every(trackValid)
  const answer = useAnswer(props, ready, () => ({
    tracks: drafts.map((x) => ({
      labelId: x.labelId,
      keyframes: x.keyframes.map((k) => ({ ...numbers(k), box: numbers(k).box as [number, number, number, number], outside: k.outside })).sort((a, b) => a.t - b.t),
      reason: null,
    })),
  }))
  const patchTrack = (key: number, p: Partial<TrackDraft>) => setDrafts((all) => all.map((x) => (x.key === key ? { ...x, ...p } : x)))
  const patchKey = (track: number, key: number, p: Partial<KeyDraft>) => setDrafts((all) => all.map((x) => (x.key === track ? { ...x, keyframes: x.keyframes.map((k) => (k.key === key ? { ...k, ...p } : k)) } : x)))
  const name = (key: string, n: number, m?: number) => `${t(key)} ${n}${m ? `.${m}` : ''}`
  return (
    <>
      <Picture row={row} />
      <div className="mt-4 space-y-3">
        <p className="text-xs text-muted-foreground">{t('datasets.annotation.tracking.hint')}</p>
        {drafts.length === 0 && <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">{t('datasets.annotation.tracking.none')}</p>}
        {drafts.map((x, n) => (
          <div key={x.key} className="space-y-2 rounded-lg border p-3">
            <div className="flex items-center gap-2">
              <Badge variant="outline">{n + 1}</Badge>
              <select className={SELECT} aria-label={name('datasets.annotation.tracking.label', n + 1)} disabled={!answer.open} value={x.labelId} onChange={(e) => patchTrack(x.key, { labelId: e.target.value })}>
                <option value="">{t('datasets.annotation.tracking.noLabel')}</option>
                {task.labels.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
              </select>
              <Button size="icon" variant="ghost" disabled={!answer.open} aria-label={name('datasets.annotation.tracking.removeTrack', n + 1)} onClick={() => setDrafts((all) => all.filter((y) => y.key !== x.key))}><X /></Button>
            </div>
            {x.keyframes.map((k, m) => (
              <div key={k.key} className="flex flex-wrap items-center gap-2 pl-6">
                <Input className="w-24" inputMode="decimal" aria-label={name('datasets.annotation.tracking.time', n + 1, m + 1)} placeholder={t('datasets.annotation.tracking.time')} disabled={!answer.open} value={k.t} onChange={(e) => patchKey(x.key, k.key, { t: e.target.value })} />
                {CORNERS.map((c, i) => (
                  <Input key={c} className="w-20" inputMode="decimal" aria-label={`${c} ${n + 1}.${m + 1}`} placeholder={c} disabled={!answer.open} value={k.box[i]} onChange={(e) => patchKey(x.key, k.key, { box: k.box.map((v, j) => (j === i ? e.target.value : v)) })} />
                ))}
                <label className="flex items-center gap-1 text-sm">
                  <input type="checkbox" disabled={!answer.open} checked={k.outside} onChange={(e) => patchKey(x.key, k.key, { outside: e.target.checked })} />
                  {t('datasets.annotation.tracking.outside')}
                </label>
                <Button size="icon" variant="ghost" disabled={!answer.open || x.keyframes.length === 1} aria-label={name('datasets.annotation.tracking.removeKeyframe', n + 1, m + 1)} onClick={() => patchTrack(x.key, { keyframes: x.keyframes.filter((y) => y.key !== k.key) })}><X /></Button>
              </div>
            ))}
            <Button className="ml-6" variant="outline" size="sm" disabled={!answer.open} onClick={() => patchTrack(x.key, { keyframes: [...x.keyframes, keyOf()] })}><Plus />{t('datasets.annotation.tracking.addKeyframe')}</Button>
          </div>
        ))}
        <Button variant="outline" size="sm" disabled={!answer.open} onClick={() => setDrafts((all) => [...all, trackOf()])}><Plus />{t('datasets.annotation.tracking.addTrack')}</Button>
      </div>
      <Footer props={props} answer={answer} ready={ready} onTakeBack={() => setDrafts([])} />
    </>
  )
}
