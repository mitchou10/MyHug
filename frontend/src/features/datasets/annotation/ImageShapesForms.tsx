import { MousePointer2, Pentagon, RectangleHorizontal, Spline, Trash2, Wand2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import type { ApiImage, ApiKeypoint, ApiTask } from './api/types'
import { useInteractive, useOutline } from './api/interactive'
import { Footer, useAnswer } from './imageParts'
import { KeypointsEditor } from './KeypointsEditor'
import { PolygonCanvas, type Pointed, type Tool } from './PolygonCanvas'
import type { ImageObject, KeypointInstance, Pt } from './store'
import type { RowFormProps } from './TaskShell'
import { color } from './ui'

const uid = () => Math.random().toString(36).slice(2, 8)
/** The size the drawing is made in when neither the server nor the browser knows the one of the image. */
const FALLBACK: [number, number] = [1000, 750]

/** The size of the image: the one the server read in the file, else the one the browser finds when it loads it. */
function useSize(image: ApiImage | null): [number, number] {
  const known: [number, number] | null = image?.width && image.height ? [image.width, image.height] : null
  const [found, setFound] = useState<{ url: string; size: [number, number] } | null>(null)
  const url = image?.url
  useEffect(() => {
    if (known || !url) return
    const probe = new Image()
    probe.onload = () => { if (probe.naturalWidth && probe.naturalHeight) setFound({ url, size: [probe.naturalWidth, probe.naturalHeight] }) }
    probe.src = url
  }, [url, known?.[0], known?.[1]])
  return known ?? (found && found.url === url ? found.size : FALLBACK)
}

// ---- shapes: detection, segmentation, lines

type Kind = 'detection' | 'segmentation' | 'polyline'
const kindOf = (type: ApiTask['type']): Kind => (type === 'image_segmentation' ? 'segmentation' : type === 'image_polyline' ? 'polyline' : 'detection')

/** Draws on the image the shapes of the task: polygons (or rectangles), regions or open lines, each with its label. */
export function ShapesForm(props: RowFormProps) {
  const { t } = useTranslation()
  const { task, row } = props
  const image = row.image
  const [W, H] = useSize(image)
  const kind = kindOf(task.type)
  const minPoints = kind === 'polyline' ? 2 : 3
  const [objects, setObjects] = useState<ImageObject[]>(() => ((row.mine ?? row.proposal?.answer)?.objects ?? []).map((o) => ({ id: uid(), label: o.labelId, points: o.points, reason: o.reason ?? undefined })))
  const [tool, setTool] = useState<Tool>('polygon')
  const [chosen, setChosen] = useState<string | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [drawing, setDrawing] = useState<Pt[]>([])
  // The label used to draw: the one chosen, else the first of the task (a shape can never be left without a label).
  const active = task.labels.some((l) => l.id === chosen) ? chosen : (task.labels[0]?.id ?? null)
  const labelName = (id: string) => task.labels.find((l) => l.id === id)?.name
  const answer = useAnswer(props, true, () => ({ objects: objects.map((o) => ({ labelId: o.label, points: o.points, reason: o.reason?.trim() || null })) }))
  const open = answer.open
  // A preannotator that is there can outline an object from a click or a box: the tool is offered only then.
  const interactive = useInteractive(task.id, kind !== 'polyline')
  const outline = useOutline(task.id, props.split, row.rowIndex)
  const outlining = interactive.data === true && kind !== 'polyline'
  const point = (what: Pointed) => {
    if (!open || !active || outline.isPending) return
    const prompt = 'box' in what ? { points: [], box: what.box, labelId: active } : { points: [{ x: what.click[0], y: what.click[1], positive: true }], labelId: active }
    outline.mutate(prompt, { onSuccess: (got) => { setObjects((all) => [...all, { id: uid(), label: active, points: got.points }]); setTool('select') } })
  }

  const finish = (points: Pt[]) => {
    if (!open || !active || points.length < minPoints || points.length > task.maxPoints) return
    setObjects((all) => [...all, { id: uid(), label: active, points }])
    setSelected(null); setDrawing([])
  }
  const remove = (id: string) => { setObjects((all) => all.filter((o) => o.id !== id)); if (selected === id) setSelected(null) }
  /** Choosing a label sets the one used to draw, and relabels the selected shape if there is one. */
  const chooseLabel = (id: string) => {
    setChosen(id)
    if (tool === 'select' && selected) setObjects((all) => all.map((o) => (o.id === selected ? { ...o, label: id } : o)))
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest('textarea,input') || !open) return
      const n = Number(e.key)
      if (n >= 1 && n <= task.labels.length) chooseLabel(task.labels[n - 1].id)
      else if (e.key === 'v') setTool('select')
      else if (e.key === 'p') setTool('polygon')
      else if (e.key === 'r' && kind === 'detection') setTool('rect')
      else if (e.key === 'o' && outlining) setTool('outline')
      else if (e.key === 'Escape') { setDrawing([]); setSelected(null) }
      else if (e.key === 'Backspace' && drawing.length) setDrawing(drawing.slice(0, -1))
      else if ((e.key === 'Delete' || e.key === 'Backspace') && selected) remove(selected)
      else if (e.key === 'Enter') { if (drawing.length >= minPoints) finish(drawing); else answer.submit() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const tools: [Tool, string, typeof Pentagon][] = [['select', 'v', MousePointer2], ['polygon', 'p', kind === 'polyline' ? Spline : Pentagon], ...(kind === 'detection' ? [['rect', 'r', RectangleHorizontal] as [Tool, string, typeof Pentagon]] : []), ...(outlining ? [['outline', 'o', Wand2] as [Tool, string, typeof Pentagon]] : [])]
  const current = tool === 'select' && selected ? objects.find((o) => o.id === selected)?.label : active

  if (!image) return null
  return (
    <div className="mt-4 grid items-start gap-4 lg:grid-cols-[1fr_20rem]">
      <div className="space-y-2">
        <PolygonCanvas file={image.path} src={image.url} width={W} height={H} objects={objects} drawing={open ? drawing : []} setDrawing={setDrawing} tool={open ? tool : 'select'} selectedId={selected} onSelect={setSelected}
          onChange={(next) => { if (open) setObjects(next) }} onFinish={finish} onPoint={point} busy={outline.isPending} kind={kind} labelName={labelName} />
        <p className="text-xs text-muted-foreground">
          {tool === 'outline' ? t('datasets.annotation.image.hintOutline') : tool === 'select' ? t('datasets.annotation.image.hintSelect') : t(kind === 'segmentation' ? 'datasets.annotation.image.hintSegment' : kind === 'polyline' ? 'datasets.annotation.image.hintPolyline' : 'datasets.annotation.image.hintDetect')}
          {drawing.length > 0 && ` · ${t('datasets.annotation.image.drawing', { n: drawing.length })}`}
        </p>
        {outline.isPending && <p role="status" className="text-xs text-muted-foreground">{t('datasets.annotation.image.outlining')}</p>}
        {outline.isError && <p role="alert" className="text-xs text-destructive">{outline.error.message} {t('datasets.annotation.image.byHand')}</p>}
        <p className="text-xs text-muted-foreground">{image.path} · {W}×{H}</p>
      </div>

      <aside className="space-y-4 rounded-lg border p-4 lg:sticky lg:top-4">
        <div className={cn('grid gap-1.5', tools.length >= 4 ? 'grid-cols-4' : tools.length === 3 ? 'grid-cols-3' : 'grid-cols-2')} role="group">
          {tools.map(([k, key, Icon]) => (
            <Button key={k} variant={tool === k ? 'default' : 'outline'} aria-pressed={tool === k} disabled={!open} title={`${t(`datasets.annotation.image.tools.${k}`)} (${key.toUpperCase()})`}
              className="h-auto flex-col gap-1 px-1 py-2 text-xs" onClick={() => { setTool(k); setDrawing([]) }}>
              <Icon className="size-5" />
              <span>{t(`datasets.annotation.image.tools.${k === 'polygon' && kind === 'polyline' ? 'line' : k}`)}</span>
            </Button>
          ))}
        </div>
        <div className="grid gap-1.5" role="group" aria-label={t('datasets.annotation.api.labels')}>
          {task.labels.map((l, i) => (
            <Button key={l.id} variant="outline" disabled={!open} aria-pressed={current === l.id} title={l.description} onClick={() => chooseLabel(l.id)}
              className={cn('h-auto justify-start gap-2 py-1.5 text-left whitespace-normal', current === l.id && 'ring-2 ring-primary')} style={current === l.id ? color(l.id) : undefined}>
              <kbd className="rounded bg-background/70 px-1.5 text-xs">{i + 1}</kbd>
              <span className="flex flex-col"><span>{l.name}</span>{l.description && <span className="text-xs font-normal opacity-80">{l.description}</span>}</span>
            </Button>
          ))}
        </div>
        {drawing.length >= minPoints && <Button size="sm" className="w-full" disabled={!open} onClick={() => finish(drawing)}>{t('datasets.annotation.image.finish')} <kbd className="rounded bg-primary-foreground/20 px-1.5 text-xs">↵</kbd></Button>}

        <div className="space-y-1.5">
          <h3 className="text-sm font-medium">{t(kind === 'segmentation' ? 'datasets.annotation.image.regions' : kind === 'polyline' ? 'datasets.annotation.image.lines' : 'datasets.annotation.image.objects')} · {objects.length}</h3>
          {!objects.length && <p className="text-xs text-muted-foreground">{t('datasets.annotation.image.none')}</p>}
          <ul className="max-h-72 space-y-1.5 overflow-y-auto">
            {objects.map((o) => (
              <li key={o.id} onClick={() => { setSelected(o.id); setTool('select') }} className={cn('space-y-1 rounded-md border p-2 text-sm', o.id === selected && 'ring-2 ring-primary')}>
                <div className="flex items-center gap-2">
                  <span className="rounded-full border px-2 py-0.5 text-xs font-medium" style={color(o.label)}>{labelName(o.label) ?? t('datasets.annotation.deletedLabel')}</span>
                  <span className="text-xs text-muted-foreground">{t('datasets.annotation.image.points', { n: o.points.length })}</span>
                  <button className="ml-auto" disabled={!open} aria-label={t('datasets.annotation.image.removeShape')} onClick={(e) => { e.stopPropagation(); remove(o.id) }}><Trash2 className="size-4" /></button>
                </div>
                {o.id === selected && <Input className="h-8" disabled={!open} aria-label={t('datasets.annotation.spanReason')} placeholder={t('datasets.annotation.spanReason')} value={o.reason ?? ''} onChange={(e) => setObjects((all) => all.map((x) => (x.id === o.id ? { ...x, reason: e.target.value } : x)))} />}
              </li>
            ))}
          </ul>
        </div>
        <Footer props={props} answer={answer} ready onTakeBack={() => { setObjects([]); setDrawing([]); setSelected(null) }} />
      </aside>
    </div>
  )
}

// ---- keypoints

/** The points of the answer, grouped by instance (the number the server gives is the order of the instance). */
const instancesOf = (points: ApiKeypoint[]): KeypointInstance[] => {
  const byInstance = new Map<number, KeypointInstance>()
  for (const k of points) {
    const found = byInstance.get(k.instance) ?? { id: uid(), points: [] }
    found.points.push({ label: k.labelId, point: [k.x, k.y], occluded: k.occluded })
    byInstance.set(k.instance, found)
  }
  return [...byInstance.entries()].sort((a, b) => a[0] - b[0]).map(([, v]) => v)
}

/** Places the named points of the task on each object of the image (a person, a sign…). */
export function KeypointsForm(props: RowFormProps) {
  const { task, row } = props
  const image = row.image
  const [W, H] = useSize(image)
  const [instances, setInstances] = useState<KeypointInstance[]>(() => instancesOf((row.mine ?? row.proposal?.answer)?.keypoints ?? []))
  // An instance with no point is not sent: it holds nothing.
  const answer = useAnswer(props, true, () => ({
    keypoints: instances.filter((i) => i.points.length).flatMap((inst, n) => inst.points.map((p) => ({ instance: n, labelId: p.label, x: p.point[0], y: p.point[1], occluded: !!p.occluded }))),
  }))
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Enter' && !(e.target as HTMLElement).closest('textarea,input')) answer.submit() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })
  if (!image) return null
  return (
    <KeypointsEditor file={image.path} src={image.url} W={W} H={H} project={{ labels: task.labels }} draft={{ instances }} setDraft={(a) => { if (answer.open) setInstances(a.instances ?? []) }}
      footer={<Footer props={props} answer={answer} ready onTakeBack={() => setInstances([])} />} />
  )
}
