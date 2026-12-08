import type { ApiRun } from './api/types'

/** How far a run given to a preannotator is: the rows done or failed, over the rows chosen. Null for a run that is not. */
export function queueProgress(run: ApiRun): { finished: number; total: number; share: number } | null {
  const q = run.queue
  if (!q) return null
  const total = q.todo + q.leased + q.done + q.failed
  const finished = q.done + q.failed
  return { finished, total, share: total ? (finished / total) * 100 : 0 }
}

/** The seconds that remain, told from the pace so far; null while there is nothing to tell it from, or nothing left. */
export function secondsLeft(run: ApiRun, now: number): number | null {
  const p = queueProgress(run)
  if (!p || !p.finished || p.finished >= p.total || run.status !== 'running') return null
  const spent = (now - Date.parse(run.createdAt)) / 1000
  return spent > 0 ? Math.round((spent / p.finished) * (p.total - p.finished)) : null
}
