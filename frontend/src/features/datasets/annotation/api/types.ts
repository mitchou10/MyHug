import type { ValueType } from '../format'
import type { Scale } from '../store'

/**
 * The kinds of task the API holds: a label per text, passages marked with labels, questions with their answers, and, on a
 * table, a label per row or a number per row.
 */
export type ApiTaskType = 'classification' | 'ner' | 'qa' | 'row_label' | 'regression' | 'cell_review' | 'column_schema'

/** The tasks that read a whole row of a table, not one column of text. */
export const isTabular = (type: ApiTaskType) => type === 'row_label' || type === 'regression' || type === 'cell_review'
/** The task that describes the columns of a table: nothing is answered row by row. */
export const isColumnar = (type: ApiTaskType) => type === 'column_schema'
/** The tasks that have no column of text to read. */
export const hasNoText = (type: ApiTaskType) => isTabular(type) || isColumnar(type)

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
  /** The column of the text: empty for a task on a table. */
  textColumn: string
  /** A regression: the numbers that may be given. */
  scale: Scale | null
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

/** A cell I flagged in a row: what is wrong, what it should be. `originalValue` is the copy the server made of it. */
export interface ApiCell { column: string; position: number; issueLabelId: string; originalValue: string | null; correctedValue: string | null; reason: string | null }
/** A corrected value that does not follow the formats of its column: kept as written, and told. */
export interface ApiCellWarning { column: string; value: string; formats: string[] }

/** Where an answer comes from: written by me, or made from a proposal of a model (kept as it was, or corrected). */
export type AnswerOrigin = 'human' | 'model_accepted' | 'model_edited'

/** My answer to one row. */
export interface ApiAnswer {
  split: string
  rowIndex: number
  status: AnswerStatus
  source: string
  origin: AnswerOrigin
  proposalId: string | null
  labelId: string | null
  reason: string | null
  versionNumber: number
  updatedAt: string
  /** A regression: the number given. */
  value: number | null
  spans: ApiSpan[]
  pairs: ApiPair[]
  warnings: ApiWarning[]
  cells: ApiCell[]
  cellWarnings: ApiCellWarning[]
}

/**
 * What a model proposed for a row. Not an answer: nothing counts until I validate it. `answer` has the shape of an answer,
 * so a form starts from it as it starts from mine; the server alone says afterwards whether I kept or corrected it.
 */
export interface ApiProposal { id: string; runId: string; confidence: number | null; answer: ApiAnswer }

/** A row to annotate: its text, or for a table its cells (in the order of the columns of the page). */
export interface ApiRow { rowIndex: number; text: string; values: unknown[]; mine: ApiAnswer | null; proposal: ApiProposal | null }
export interface ApiRows { split: string; splits: string[]; total: number; columns: string[]; rows: ApiRow[] }

export interface ApiProgress {
  total: number
  mine: number
  mineSubmitted: number
  answeredRows: number
  annotators: number
  byLabel: { labelId: string; answers: number }[]
}

/** A column of the schema of a dataset: what the files say (`dtype`) and what someone said it should hold. */
export interface ApiSchemaColumn {
  id: string
  position: number
  name: string
  dtype: string
  valueType: ValueType
  formats: string[]
  unit: string | null
  description: string
  role: string | null
  isRowKey: boolean
}
export interface ApiSchema { version: number; columns: ApiSchemaColumn[]; nullTokens: string[]; canEdit: boolean }

/** What a person said of a column (a task that describes the columns). */
export interface ApiColumnDescription {
  column: string
  annotator: string
  annotatorUsername: string
  roleLabelId: string | null
  valueType: ValueType
  formats: string[]
  unit: string | null
  description: string
  updatedAt: string
}
export interface ApiColumnSummary { column: ApiSchemaColumn; proposals: ApiColumnDescription[]; disagreements: string[] }

/** A run: one model, one version, the proposals it sent. The platform runs no model: the sender is a script (see the SDK). */
export interface ApiRun {
  id: string
  taskId: string
  status: 'running' | 'stopped' | 'done' | 'deleted'
  model: string
  version: string
  expected: number | null
  startedByUsername: string
  createdAt: string
  /** The proposals it holds, those still shown, and what people decided of them. */
  proposals: number
  active: number
  accepted: number
  edited: number
  rejected: number
  canEdit: boolean
}

/** What was decided of the proposals of one version of a model. The rates are 0 to 1. */
export interface ApiModelStats {
  model: string
  version: string
  decided: number
  accepted: number
  edited: number
  rejected: number
  acceptRate: number
  editRate: number
  rejectRate: number
  score: number
  /** How much of a corrected proposal was redone, 0 to 1. */
  meanEditScore: number | null
  meanDecisionMs: number | null
}
export interface ApiStats { models: ApiModelStats[]; mineOnly: boolean }
export interface ApiBatchResult { created: number; replaced: number; skipped: number; rejected: { index: number; message: string }[] }
