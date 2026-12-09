import type { ApiTraining } from './api/trainings'

/** How far a job is, from what the trainer says (0 to 1): null while it says nothing. */
export const fractionDone = (job: ApiTraining): number | null => (job.status === 'done' ? 1 : job.progress)

/** The seconds that remain, told from the pace so far; null while there is nothing to tell it from, or nothing left. */
export function trainingSecondsLeft(job: ApiTraining, now: number): number | null {
  if (job.status !== 'running' || !job.startedAt || !job.progress || job.progress >= 1) return null
  const spent = (now - Date.parse(job.startedAt)) / 1000
  return spent > 0 ? Math.round((spent / job.progress) * (1 - job.progress)) : null
}

/** The numbers of a curve: the metric a trainer reports the most (`loss` first), in the order it reported them. */
export function curveOf(job: ApiTraining): { name: string; values: number[] } | null {
  const counts = new Map<string, number>()
  for (const p of job.history) for (const k of Object.keys(p.metrics)) counts.set(k, (counts.get(k) ?? 0) + 1)
  const name = counts.has('loss') ? 'loss' : [...counts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0]
  if (!name) return null
  const values = job.history.flatMap((p) => (name in p.metrics ? [p.metrics[name]] : []))
  return values.length >= 2 ? { name, values } : null
}

/** The points of a polyline in a box of `width` by `height`: the curve of a series of numbers. */
export function polyline(values: number[], width: number, height: number, pad = 4): string {
  const low = Math.min(...values), high = Math.max(...values), span = high - low || 1
  return values.map((v, i) => `${(pad + (i / (values.length - 1)) * (width - 2 * pad)).toFixed(1)},${(height - pad - ((v - low) / span) * (height - 2 * pad)).toFixed(1)}`).join(' ')
}
