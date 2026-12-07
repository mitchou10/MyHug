import type { ApiRange } from './api/types'

/** A word of a text with where it stands in it, in characters (the end is excluded). */
export interface Word extends ApiRange { text: string }

/** The words of a text, as the person sees them: runs of non-blank characters. */
export const wordsOf = (text: string): Word[] => [...text.matchAll(/\S+/g)].map((m) => ({ start: m.index, end: m.index + m[0].length, text: m[0] }))

/** A selection is made of words (the first one and the last one, as indices). The server wants characters. */
export interface Selection { a: number; b: number }
export const toChars = (words: Word[], sel: Selection): ApiRange => ({ start: words[Math.min(sel.a, sel.b)].start, end: words[Math.max(sel.a, sel.b)].end })

/** True when the word is inside the passage, even partly (the passages the server holds may not follow the words). */
export const covers = (r: ApiRange, w: Word) => r.start < w.end && r.end > w.start

export const sameRange = (x: ApiRange, y: ApiRange) => x.start === y.start && x.end === y.end
