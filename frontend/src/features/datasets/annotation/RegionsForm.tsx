import { Plus, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import type { ApiRegion } from './api/types'
import { Footer, Picture, useAnswer } from './imageParts'
import type { RowFormProps } from './TaskShell'

interface Draft { key: number; start: string; end: string; track: number; labelId: string; text: string }
let draftKey = 0
const draftOf = (r?: ApiRegion): Draft => ({ key: ++draftKey, start: r ? String(r.start) : '', end: r ? String(r.end) : '', track: r?.track ?? 0, labelId: r?.labelIds[0] ?? '', text: r?.text ?? '' })
const SELECT = 'h-9 rounded-md border bg-background px-2 text-sm disabled:opacity-50'

/** Segments and transcription: the stretches of a sound, a video or a series, each on a track, with a label and, for a transcription, a text. */
export function RegionsForm(props: RowFormProps) {
  const { t } = useTranslation()
  const { task, row } = props
  const series = task.type.startsWith('timeseries')
  const transcribing = task.type === 'audio_transcription'
  const [drafts, setDrafts] = useState<Draft[]>((row.mine ?? row.proposal?.answer)?.regions.map(draftOf) ?? [])
  const valid = (d: Draft) => d.start.trim() !== '' && d.end.trim() !== '' && Number(d.end) > Number(d.start) && Number(d.start) >= 0
  const useful = (d: Draft) => (transcribing ? d.text.trim() !== '' || d.labelId !== '' : d.labelId !== '')
  const ready = drafts.every((d) => valid(d) && useful(d))
  const answer = useAnswer(props, ready, () => ({
    regions: drafts.map((d) => ({ start: Number(d.start), end: Number(d.end), track: d.track, labelIds: d.labelId ? [d.labelId] : [], text: transcribing ? d.text.trim() || null : null, reason: null })),
  }))
  const patch = (key: number, p: Partial<Draft>) => setDrafts((all) => all.map((d) => (d.key === key ? { ...d, ...p } : d)))
  const tracks = task.tracks.length ? task.tracks : ['']
  return (
    <>
      <Picture row={row} />
      <div className="mt-4 space-y-3">
        <p className="text-xs text-muted-foreground">{t(series ? 'datasets.annotation.regions.hintPoints' : 'datasets.annotation.regions.hintSeconds')}</p>
        {drafts.length === 0 && <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">{t('datasets.annotation.regions.none')}</p>}
        {drafts.map((d, n) => (
          <div key={d.key} className="space-y-2 rounded-lg border p-3">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="outline">{n + 1}</Badge>
              <Input className="w-28" inputMode="decimal" aria-label={`${t('datasets.annotation.regions.start')} ${n + 1}`} placeholder={t('datasets.annotation.regions.start')} disabled={!answer.open} value={d.start} onChange={(e) => patch(d.key, { start: e.target.value })} />
              <Input className="w-28" inputMode="decimal" aria-label={`${t('datasets.annotation.regions.end')} ${n + 1}`} placeholder={t('datasets.annotation.regions.end')} disabled={!answer.open} value={d.end} onChange={(e) => patch(d.key, { end: e.target.value })} />
              <select className={SELECT} aria-label={`${t('datasets.annotation.regions.label')} ${n + 1}`} disabled={!answer.open} value={d.labelId} onChange={(e) => patch(d.key, { labelId: e.target.value })}>
                <option value="">{t('datasets.annotation.regions.noLabel')}</option>
                {task.labels.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
              </select>
              {tracks.length > 1 && (
                <select className={SELECT} aria-label={`${t('datasets.annotation.regions.track')} ${n + 1}`} disabled={!answer.open} value={d.track} onChange={(e) => patch(d.key, { track: Number(e.target.value) })}>
                  {tracks.map((name, i) => <option key={i} value={i}>{name}</option>)}
                </select>
              )}
              <Button size="icon" variant="ghost" disabled={!answer.open} aria-label={`${t('datasets.annotation.regions.remove')} ${n + 1}`} onClick={() => setDrafts((all) => all.filter((x) => x.key !== d.key))}><X /></Button>
            </div>
            {transcribing && <Input aria-label={`${t('datasets.annotation.regions.text')} ${n + 1}`} placeholder={t('datasets.annotation.regions.text')} disabled={!answer.open} value={d.text} onChange={(e) => patch(d.key, { text: e.target.value })} />}
          </div>
        ))}
        <Button variant="outline" size="sm" disabled={!answer.open} onClick={() => setDrafts((all) => [...all, draftOf()])}><Plus />{t('datasets.annotation.regions.add')}</Button>
      </div>
      <Footer props={props} answer={answer} ready={ready} onTakeBack={() => setDrafts([])} />
    </>
  )
}
