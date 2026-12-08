import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useRuns } from './api/preannotations'
import type { ReviewOrder } from './api/tasks'
import type { ApiTask } from './api/types'

/** What a person chose to see of the proposals of a task: how sure they must be, and in which order to review them. */
export interface ReviewPrefs { minConfidence: number | null; order: ReviewOrder | null }
export const noPrefs: ReviewPrefs = { minConfidence: null, order: null }
export const THRESHOLDS = [0.3, 0.5, 0.6, 0.7, 0.8, 0.9]

const keyOf = (taskId: string) => `myhug.review.${taskId}`

function read(taskId: string): ReviewPrefs {
  try {
    const found = JSON.parse(localStorage.getItem(keyOf(taskId)) ?? 'null') as Partial<ReviewPrefs> | null
    const min = found?.minConfidence
    const order = found?.order
    return {
      minConfidence: typeof min === 'number' && min > 0 && min <= 1 ? min : null,
      order: order === 'confidence_asc' || order === 'confidence_desc' ? order : null,
    }
  } catch { return noPrefs }
}

/** The choices of this person for this task, remembered in the browser. */
export function useReviewPrefs(taskId: string): [ReviewPrefs, (next: ReviewPrefs) => void] {
  const [prefs, setPrefs] = useState<ReviewPrefs>(() => read(taskId))
  const save = (next: ReviewPrefs) => {
    setPrefs(next)
    try { localStorage.setItem(keyOf(taskId), JSON.stringify(next)) } catch { /* a browser that keeps nothing: the choice lasts the visit */ }
  }
  return [prefs, save]
}

/** Hides the proposals that are less sure than a threshold, and puts the rows that have one in order of confidence. Shown
 * only when the task has proposals; a table takes the threshold only (`withOrder` false). */
export function ReviewControls({ task, prefs, onChange, left, withOrder = true }: { task: ApiTask; prefs: ReviewPrefs; onChange: (next: ReviewPrefs) => void; left?: number | null; withOrder?: boolean }) {
  const { t } = useTranslation()
  const runs = useRuns(task.id, task.canAnnotate)
  if (!task.canAnnotate || !runs.data?.some((r) => r.active > 0)) return null
  return (
    <div role="group" aria-label={t('datasets.annotation.review.title')} className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border bg-muted/30 px-3 py-2 text-sm">
      <label className="flex items-center gap-2">
        <span className="text-muted-foreground">{t('datasets.annotation.review.min')}</span>
        <select className="h-8 rounded-md border bg-background px-2" value={prefs.minConfidence ?? ''} onChange={(e) => onChange({ ...prefs, minConfidence: e.target.value ? Number(e.target.value) : null })}>
          <option value="">{t('datasets.annotation.review.all')}</option>
          {THRESHOLDS.map((v) => <option key={v} value={v}>{t('datasets.annotation.review.atLeast', { n: Math.round(v * 100) })}</option>)}
        </select>
      </label>
      {withOrder && (
        <label className="flex items-center gap-2">
          <span className="text-muted-foreground">{t('datasets.annotation.review.order')}</span>
          <select className="h-8 rounded-md border bg-background px-2" value={prefs.order ?? ''} onChange={(e) => onChange({ ...prefs, order: (e.target.value || null) as ReviewOrder | null })}>
            <option value="">{t('datasets.annotation.review.inOrder')}</option>
            <option value="confidence_asc">{t('datasets.annotation.review.leastSure')}</option>
            <option value="confidence_desc">{t('datasets.annotation.review.mostSure')}</option>
          </select>
        </label>
      )}
      {prefs.order && left !== null && left !== undefined && <span className="ml-auto text-muted-foreground">{t('datasets.annotation.review.left', { count: left })}</span>}
    </div>
  )
}
