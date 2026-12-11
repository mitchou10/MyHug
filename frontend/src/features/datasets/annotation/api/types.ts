import type { ValueType } from '../format'
import type { Scale } from '../store'

/**
 * The kinds of task the API holds: a label per text, passages marked with labels, questions with their answers, and, on a
 * table, a label per row or a number per row. On images: labels, descriptions or questions about each image.
 */
export type ApiTaskType = 'classification' | 'ner' | 'qa' | 'row_label' | 'regression' | 'cell_review' | 'column_schema' | 'image_classification' | 'image_caption' | 'image_vqa' | 'image_detection' | 'image_segmentation' | 'image_polyline' | 'image_keypoints'
  | 'audio_classification' | 'audio_caption' | 'video_classification' | 'video_caption' | 'timeseries_classification' | 'timeseries_caption' | 'audio_segments' | 'audio_transcription' | 'video_segments' | 'video_tracking' | 'timeseries_segments'
  | 'image_rating' | 'audio_rating' | 'video_rating' | 'timeseries_rating' | 'text_to_text' | 'preference'

/** The tasks that read a whole row of a table, not one column of text. */
export const isTabular = (type: ApiTaskType) => type === 'row_label' || type === 'regression' || type === 'cell_review'
/** The task that describes the columns of a table: nothing is answered row by row. */
export const isColumnar = (type: ApiTaskType) => type === 'column_schema'
/** The tasks on images: one row per image of the dataset. */
export const isImage = (type: ApiTaskType) => type.startsWith('image_')
/** The tasks on a sound, a video or a series: one answer for the whole element. */
export const isTimed = (type: ApiTaskType) => type.startsWith('audio_') || type.startsWith('video_') || type.startsWith('timeseries_')
/** The tasks that mark stretches of a sound, a video or a series, on the tracks of the task. */
export const isRegional = (type: ApiTaskType) => type.endsWith('_segments') || type === 'audio_transcription'
/** The task that follows objects through a video: a track for each object, a box at each of its keyframes. */
export const isTracking = (type: ApiTaskType) => type === 'video_tracking'
/** The tasks that choose one label (or several) for the element, and the ones that describe it. */
export const isChoosing = (type: ApiTaskType) => type.endsWith('_classification')
/** The tasks that give a number on a scale to the element. */
export const isRating = (type: ApiTaskType) => type.endsWith('_rating')
/** The task where a person writes the text a row should give (a translation, a summary…). */
export const isWriting = (type: ApiTaskType) => type === 'text_to_text'
/** The task where two outputs of a prompt are compared: which one is better, or a tie. */
export const isPreference = (type: ApiTaskType) => type === 'preference'
export const isCaptioning = (type: ApiTaskType) => type.endsWith('_caption')
/** The tasks whose rows are images, sounds, videos or series, not rows of a table. */
/** The tasks on images a model can propose an answer for: a label, a text, questions, shapes or points. */
export const isProposableImage = (type: ApiTaskType) => type === 'image_classification' || type === 'image_caption' || type === 'image_vqa' || type === 'image_detection' || type === 'image_segmentation' || type === 'image_polyline' || type === 'image_keypoints' || type === 'image_rating'
/** The tasks on sounds, videos and series a model can propose an answer for: a label, a text, or stretches of time. */
export const isProposableTimed = (type: ApiTaskType) => ['audio_classification', 'audio_caption', 'audio_segments', 'audio_transcription', 'video_classification', 'video_caption', 'video_segments', 'video_tracking', 'timeseries_classification', 'timeseries_caption', 'timeseries_segments', 'audio_rating', 'video_rating', 'timeseries_rating'].includes(type)
export const isElement = (type: ApiTaskType) => isImage(type) || isTimed(type)
/** The tasks where shapes are drawn on the image: boxes and polygons (detection), regions (segmentation), lines. */
export const isShapes = (type: ApiTaskType) => type === 'image_detection' || type === 'image_segmentation' || type === 'image_polyline'
/** The tasks that have no column of text to read. */
export const hasNoText = (type: ApiTaskType) => isTabular(type) || isColumnar(type) || isElement(type) || isPreference(type)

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
  /** A regression or a rating: the numbers that may be given. */
  scale: Scale | null
  /** A text to text task: what is asked, a column of references to compare with (empty when none), and how many texts a row takes. */
  instruction: string
  referenceColumn: string
  maxAnswers: number
  /** A preference: the column of the prompt (empty when none), the two columns of outputs (A then B) and the criteria to tick. */
  promptColumn: string
  outputColumns: string[]
  criteria: string[]
  /** A classification of images: an image may have several labels. */
  multiple: boolean
  /** A task of shapes: the most points in one shape. */
  maxPoints: number
  /** A task of regions: the names of its tracks. */
  tracks: string[]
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

/** A shape drawn on an image: its label and its points, as fractions of the image (0 to 1). */
export interface ApiShape { labelId: string; points: [number, number][]; reason: string | null }
/** A named point of an instance (one person, one sign…) on an image. */
/** A stretch of a sound or a video (seconds), or of a series (the place of its points), on one track. */
export interface ApiRegion { start: number; end: number; track: number; labelIds: string[]; text: string | null; reason: string | null }
/** An object followed through a video: its label and the keyframes of its box (times in seconds, corners as fractions of the frame). */
export interface ApiKeyframe { t: number; box: [number, number, number, number]; outside: boolean }
export interface ApiTrack { labelId: string; keyframes: ApiKeyframe[]; reason: string | null }
export interface ApiKeypoint { instance: number; labelId: string; x: number; y: number; occluded: boolean }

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
  /** An image: its labels (when the task allows several) and its descriptions. */
  labels: string[]
  captions: string[]
  /** A preference: the criteria that made the choice, and which output I was shown first (`A` or `B`). */
  criteria: string[]
  shownFirst: 'A' | 'B' | null
  /** An image: the shapes drawn on it and the points of its instances. */
  objects: ApiShape[]
  keypoints: ApiKeypoint[]
  /** A sound, a video or a series: its stretches. */
  regions: ApiRegion[]
  /** A video: the objects followed through it. */
  tracks: ApiTrack[]
}

/**
 * What a model proposed for a row. Not an answer: nothing counts until I validate it. `answer` has the shape of an answer,
 * so a form starts from it as it starts from mine; the server alone says afterwards whether I kept or corrected it.
 */
export interface ApiProposal { id: string; runId: string; confidence: number | null; answer: ApiAnswer }

/** A row to annotate: its text, or for a table its cells (in the order of the columns of the page). */
export interface ApiRow { rowIndex: number; text: string; reference: string | null; outputs: string[] | null; shownFirst: 'A' | 'B' | null; values: unknown[]; mine: ApiAnswer | null; proposal: ApiProposal | null; image: ApiImage | null; media: ApiMedia | null; series: ApiSeries | null }

/** The image of a row: where to fetch it, and its size in pixels (none when the file is not a readable PNG, JPEG or WebP). */
export interface ApiImage { path: string; url: string; width: number | null; height: number | null }
/** The sound or the video of a row: where to play it, what draws it (none while it is not ready) and what is known of it. */
export interface ApiMedia {
  path: string; url: string; peaksUrl: string | null; proxyUrl: string | null; durationS: number
  sampleRate: number | null; channels: number | null; fps: number | null; width: number | null; height: number | null
}
/** The series of a row: what is known of it without reading its values. */
export interface ApiSeries { id: string; key: string; points: number; timeColumn: string | null; start: string | null; end: string | null; freq: string | null; valueColumns: string[] }
/** `left`: in a review by confidence, the proposals still to decide. */
export interface ApiRows { split: string; splits: string[]; total: number; columns: string[]; rows: ApiRow[]; left: number | null }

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
/** What a model proposed for a column: nothing counts until the person describes the column (or rejects it). */
export interface ApiColumnSuggestion { id: string; runId: string; confidence: number | null; column: string; roleLabelId: string | null; valueType: ValueType; formats: string[]; unit: string | null; description: string }
export interface ApiColumnSummary { column: ApiSchemaColumn; proposals: ApiColumnDescription[]; disagreements: string[] }

/** A run: one model, one version, the proposals it sent. The platform runs no model: the sender is a script (see the SDK). */
export interface ApiRun {
  id: string
  taskId: string
  status: 'queued' | 'running' | 'stopped' | 'done' | 'failed' | 'deleted'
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
  updatedAt: string
  /** `owner/name`, when the run was given to a preannotator that takes the rows itself. */
  preannotator: string | null
  /** Why a run failed. */
  error: string | null
  /** The rows of such a run, by where they are. */
  queue: ApiQueue | null
  /** Whether that preannotator is there now: a run that goes on without it is waiting. */
  preannotatorOnline: boolean | null
  params: Record<string, unknown>
  selection: { mode?: string; size?: number | null; seed?: number | null; total?: number }
}
export interface ApiQueue { todo: number; leased: number; done: number; failed: number }
export interface ApiFailedItem { split: string; rowIndex: number; tries: number; message: string }

/** What a person may set when asking a preannotator to work. */
export interface ApiParam { name: string; type: 'string' | 'integer' | 'number' | 'boolean' | 'choice'; default: unknown; min: number | null; max: number | null; choices: string[]; description: string }
/** A program that registered itself and says what it can do. */
export interface ApiPreannotator {
  owner: string
  name: string
  version: string
  description: string
  taskTypes: string[]
  modalities: string[]
  languages: string[]
  maxBatch: number
  params: ApiParam[]
  shared: boolean
  online: boolean
  left: boolean
  lastSeenAt: string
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
  /** By how sure the model said it was (fifths): the bands where something was decided. */
  bands: ApiBand[]
}
export interface ApiBand { low: number; high: number; decided: number; accepted: number; edited: number; rejected: number; acceptRate: number }
export interface ApiStats { models: ApiModelStats[]; mineOnly: boolean }
export interface ApiBatchResult { created: number; replaced: number; skipped: number; rejected: { index: number; message: string }[] }
