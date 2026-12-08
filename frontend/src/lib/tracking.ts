/** The box of a tracked object: `[x1, y1, x2, y2]`, fractions of the frame (0 to 1). */
export type Box = [number, number, number, number]
export interface Keyframe { t: number; box: Box; outside?: boolean }

/**
 * Where the box of a track is at time `t` (seconds): nothing before the first keyframe, a straight line between two
 * keyframes that are seen, held after the last one, and hidden from a keyframe that is `outside` until the next one that is
 * not. The server works it out the same way (`backend/app/services/tracking.py`): both are tested with `trackingVectors.json`.
 */
export function boxAt(keyframes: readonly Keyframe[], t: number): Box | null {
  const k = [...keyframes].sort((a, b) => a.t - b.t)
  if (!k.length || t < k[0].t - 1e-6) return null
  const i = k.findIndex((x) => x.t > t + 1e-6)
  const a = i < 0 ? k[k.length - 1] : k[i - 1]
  const b = i < 0 ? undefined : k[i]
  if (a.outside) return null
  if (!b || b.outside) return a.box
  const f = (t - a.t) / (b.t - a.t)
  return a.box.map((v, j) => v + (b.box[j] - v) * f) as Box
}

/** The stretches during which a track is seen, in seconds, up to the end of the video. */
export function visibleSpans(keyframes: readonly Keyframe[], duration: number): [number, number][] {
  const k = [...keyframes].sort((a, b) => a.t - b.t)
  return k.flatMap((x, i): [number, number][] => (x.outside ? [] : [[x.t, k[i + 1]?.t ?? duration]]))
}
