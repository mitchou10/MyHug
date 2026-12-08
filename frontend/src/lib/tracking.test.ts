import { describe, expect, it } from 'vitest'
import { boxAt, visibleSpans, type Box, type Keyframe } from './tracking'
import vectors from './trackingVectors.json'

const tracks = vectors.tracks as unknown as Record<string, Keyframe[]>

describe('boxAt', () => {
  it.each(vectors.cases.map((c) => [`${c.track} at ${c.t}`, c] as const))('%s', (_, c) => {
    const found = boxAt(tracks[c.track], c.t)
    if (c.box === null) expect(found).toBeNull()
    else (found as Box).forEach((v, i) => expect(v).toBeCloseTo((c.box as number[])[i], 6))
  })
})

describe('visibleSpans', () => {
  it('goes from each keyframe that is seen to the next one, or to the end', () => {
    expect(visibleSpans(tracks.left, 8)).toEqual([[1, 3], [6, 8]])
    expect(visibleSpans(tracks.empty, 8)).toEqual([])
  })
})
