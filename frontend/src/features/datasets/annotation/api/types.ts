/** A task of annotation as the API holds it: the text of each row of a dataset gets one label of a list. */
export interface ApiLabel { id: string; name: string; description: string; position: number }

export interface ApiTask {
  id: string
  /** `owner/name` of the dataset. */
  dataset: string
  name: string
  type: 'classification'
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
