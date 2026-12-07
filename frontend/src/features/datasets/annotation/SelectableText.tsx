import { useRef, useState, type MouseEvent, type ReactNode } from 'react'
import { cn } from '@/lib/utils'
import { hue } from '../components/viewers/seed'
import type { ApiRange } from './api/types'
import { covers, type Selection, type Word } from './passages'
import { color } from './ui'

/** What is painted on the text: a passage with the id its colour comes from. `entity`: paints the word; the others are bars below it. */
export interface Paint { range: ApiRange; id: string; tag: string; entity?: boolean }

/**
 * A text whose words are selected with the mouse: a click takes a word, shift + click extends the selection, a drag takes
 * the words it crosses. The parent keeps the selection (it needs it for the keys) and gives what the floating menu holds.
 */
export function SelectableText({ words, paints, underlined = [], selection, onSelect, menu, disabled = false }: {
  words: Word[]
  paints: Paint[]
  /** Passages that stand out (the answers of the questions). */
  underlined?: ApiRange[]
  selection: Selection | null
  onSelect: (s: Selection | null) => void
  /** The content of the menu next to the selection. */
  menu: ReactNode
  disabled?: boolean
}) {
  const card = useRef<HTMLDivElement>(null)
  /** Where the menu floats, relative to the card. */
  const [at, setAt] = useState<{ left: number; top: number } | null>(null)
  const lo = selection ? Math.min(selection.a, selection.b) : 0
  const hi = selection ? Math.max(selection.a, selection.b) : 0

  const choose = (s: Selection | null, rect?: DOMRect) => {
    if (!s || !rect || !card.current) { onSelect(null); setAt(null); return }
    const c = card.current.getBoundingClientRect()
    onSelect(s)
    setAt({ left: rect.left - c.left + rect.width / 2, top: rect.bottom - c.top + 6 })
  }
  const clickWord = (i: number, e: MouseEvent<HTMLElement>) => {
    if (disabled || !window.getSelection()?.isCollapsed) return
    choose(e.shiftKey && selection ? { a: selection.a, b: i } : { a: i, b: i }, e.currentTarget.getBoundingClientRect())
  }
  const dragged = () => {
    const s = window.getSelection()
    if (disabled || !s || s.isCollapsed || !s.rangeCount) return
    const r = s.getRangeAt(0)
    const hit = [...(card.current?.querySelectorAll<HTMLElement>('[data-i]') ?? [])].filter((el) => {
      if (!r.intersectsNode(el)) return false
      // A word only touched by the edge of the selection does not count.
      const w = document.createRange()
      w.selectNodeContents(el)
      return r.compareBoundaryPoints(Range.START_TO_END, w) > 0 && r.compareBoundaryPoints(Range.END_TO_START, w) < 0
    })
    if (!hit.length) return
    const ids = hit.map((el) => Number(el.dataset.i))
    const rects = r.getClientRects()
    choose({ a: Math.min(...ids), b: Math.max(...ids) }, rects[rects.length - 1] ?? r.getBoundingClientRect())
    s.removeAllRanges()
  }

  return (
    <div ref={card} className="relative mt-6 rounded-xl border p-6" onMouseDown={(e) => { if (!(e.target as HTMLElement).closest('[data-i],[role=menu]')) choose(null) }}>
      <p className="text-lg leading-[2.75rem]" onMouseUp={dragged}>
        {words.map((w, i) => {
          const covering = paints.filter((p) => covers(p.range, w))
          // The first entity paints the word; every other passage is a stacked bar below it.
          const entity = covering.find((p) => p.entity)
          const bars = covering.filter((p) => p !== entity)
          const picked = !!selection && i >= lo && i <= hi
          return (
            <span key={i} style={bars.length ? { boxShadow: bars.map((p, n) => `inset 0 -${(n + 1) * 3}px 0 hsl(${hue(p.id)} 60% 50%)`).join(',') } : undefined}>
              <span data-i={i} onClick={(e) => clickWord(i, e)} style={entity ? color(entity.id) : undefined}
                className={cn('rounded border border-transparent px-1 py-0.5', !disabled && 'cursor-text', !entity && !disabled && 'hover:bg-muted',
                  underlined.some((r) => covers(r, w)) && 'font-semibold underline decoration-2 underline-offset-4', picked && 'bg-primary/20 ring-2 ring-primary')}>
                {w.text}
              </span>
              {covering.filter((p) => p.range.end <= w.end && p.range.end > w.start).map((p) => (
                <sup key={`${p.range.start}-${p.id}`} className="mx-0.5 rounded border px-1 text-[10px] font-semibold" style={color(p.id)}>{p.tag}</sup>
              ))}{' '}
            </span>
          )
        })}
      </p>
      {selection && at && (
        <div role="menu" style={{ left: at.left, top: at.top }} className="absolute z-20 w-64 -translate-x-1/2 space-y-1 rounded-lg border bg-popover p-1.5 text-popover-foreground shadow-lg">
          <p className="truncate px-1.5 pt-0.5 text-xs text-muted-foreground">« {words.slice(lo, hi + 1).map((w) => w.text).join(' ')} »</p>
          {menu}
        </div>
      )}
    </div>
  )
}
