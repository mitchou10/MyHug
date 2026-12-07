import type { ValueType } from '../format'

/** The kinds of task the API holds: a label per text, passages marked with labels, or questions with their answers. */
export type ApiTaskType = 'classification' | 'ner' | 'qa'

/**
 * A label of a task. `kind`, `valueType`, `formats` and `examples` are for the extraction of entities only (the server gives
 * the other tasks the defaults).
 */
export interface ApiLabel {
  id: string
  name: string
  description: string
  position: number
  kind: 'entity' | 'semantic'
  valueType: ValueType
  formats: string[]
  examples: string[]
}

export interface ApiTask {
  id: string
  /** `owner/name` of the dataset. */
  dataset: string
  name: string
  type: ApiTaskType
  status: 'open' | 'closed'
  textColumn: string
  labels: ApiLabel[]
  createdByUsername: string
  createdAt: string
  /** Who may change the task (its labels, its name, its status): the people who can edit the dataset. */
  canEdit: boolean
  /** Who may answer: anyone who can see the dataset, while the task is open. */
  canAnnotate: boolean
}

export type AnswerStatus = 'draft' | 'submitted'

/** A passage of a text, in characters: the first one, and the one after the last (the end is excluded). */
export interface ApiRange { start: number; end: number }
export interface ApiSpan extends ApiRange { labelId: string; text: string; value: string | null; reason: string | null }
export interface ApiPair { question: string; answer: string; answerSpan: ApiRange | null; sources: (ApiRange & { text: string })[]; reason: string | null }
/** A value that does not follow the formats of its label: the server kept it as written, and tells. */
export interface ApiWarning extends ApiRange { labelId: string; value: string; message: string }

/** My answer to one row. `source`: `human`, or the model whose proposal it started from. */
export interface ApiAnswer {
  split: string
  rowIndex: number
  status: AnswerStatus
  source: string
  labelId: string | null
  reason: string | null
  versionNumber: number
  updatedAt: string
  spans: ApiSpan[]
  pairs: ApiPair[]
  warnings: ApiWarning[]
}

export interface ApiRow { rowIndex: number; text: string; mine: ApiAnswer | null }
export interface ApiRows { split: string; splits: string[]; total: number; rows: ApiRow[] }

export interface ApiProgress {
  total: number
  mine: number
  mineSubmitted: number
  answeredRows: number
  annotators: number
  byLabel: { labelId: string; answers: number }[]
}
