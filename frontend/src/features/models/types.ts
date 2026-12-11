import type { TaskType } from '../datasets/annotation/store'
import type { Modality } from '../datasets/mockData'

/** The kinds of data a model can read, in the order of the filters. */
export const INPUTS: Modality[] = ['text', 'image', 'audio', 'video', 'tabular', 'timeseries']

export type Visibility = 'public' | 'private'

/** What can be tried, for everybody: what the model takes and gives, never where it is. */
export interface Serving {
  kind: 'mlflow' | 'custom'
  input: Modality
  output: Output
}

/** What a model gives back when it is tried: labels, boxes, a text, numbers, anything else (json), or a medium it made. */
export const OUTPUTS = ['labels', 'boxes', 'text', 'values', 'json', 'image', 'audio', 'video'] as const
export type Output = (typeof OUTPUTS)[number]

/** A model, as the list and the page show it. */
export interface Model {
  id: string
  owner: string
  name: string
  /** `owner/name`: how a model is named everywhere. */
  address: string
  description: string
  tasks: TaskType[]
  inputs: Modality[]
  library: string
  languages: string[]
  license: string
  tags: string[]
  visibility: Visibility
  codeUrl: string | null
  parameters: number | null
  trainedOn: string[]
  /** Whether a program that serves it is there, and which versions the ones that are there serve. */
  online: boolean
  servedVersions: number[]
  /** Whether any program is registered for it, there or not: a model with none is neither online nor offline. */
  hasRuntimes: boolean
  /** Whether a program that somebody who cannot edit the model runs may serve it (the inputs go to that person). */
  allowExternalRuntimes: boolean
  downloads: number
  likes: number
  liked: boolean
  /** The number of the latest version: 0 for a model that has none. */
  version: number
  sizeBytes: number
  createdByUsername: string
  createdAt: string
  updatedAt: string
  /** Only on the page of a model. */
  card: string
  canEdit: boolean
  serving: Serving | null
}

export type CodeState = 'unresolved' | 'resolving' | 'pinned' | 'unverified' | 'failed'

export interface CodeRef {
  url: string
  ref: string | null
  refKind: string
  path: string | null
  entrypoint: string | null
  sha: string | null
  state: CodeState
  error: string | null
  /** The page of the code at the exact commit: there only once it is pinned. */
  treeUrl: string | null
}

export type VersionStatus = 'pending' | 'processing' | 'ready' | 'failed'

export interface ModelVersion {
  number: number
  status: VersionStatus
  error: string | null
  sizeBytes: number
  message: string
  servable: boolean
  code: CodeRef | null
  /** Where it comes from, for a version a training made: null for one somebody sent. */
  provenance: Provenance | null
  /** What it stands on: files in our store, a repository, or (said by its author, with no file) an endpoint or a program that serves it. */
  standsOn: 'weights' | 'code' | 'endpoint' | 'served'
  /** The author's name for it (`1.2.0`), unique in the model; the number is the platform's. */
  label: string | null
  /** What it takes, gives and lets be set when calling it; null for a version that did not say. */
  contract: Contract | null
  /** The metric that stands as its summary: computed by the platform, or declared by the author (`source` says). */
  headline: Headline | null
  /** The datasets it was trained on, as the reader may see them. */
  trainedOn: TrainedOn[]
  /** What it was made with: a record, not a contract. */
  hyperparameters: Record<string, unknown> | null
  createdByUsername: string
  createdAt: string
}

export interface ContractField {
  name: string
  kind: 'text' | 'image' | 'audio' | 'video' | 'table' | 'number' | 'series'
  shape: (number | null)[] | null
  columns: { name: string; type: string }[] | null
  note: string
}
export interface Contract {
  input: ContractField[]
  output: { fields: ContractField[]; task: string | null; labels: string[] | null; value: ContractField | null }
  params: { name: string; type: string; default: unknown; min: number | null; max: number | null; choices: string[]; description: string }[]
}

/** Where a version made by a training comes from. What the platform counted is apart from `declared`: what the trainer says. */
export interface Provenance {
  trainingJob: string
  /** `owner/name` of the dataset and the number of its version. */
  dataset: string
  datasetVersion: number | null
  task: string
  trainRows: number
  heldOutRows: number
  /** How the rows were held out: a split, or a fraction. */
  holdout: { split?: string; fraction?: number; seed?: number }
  params: Record<string, unknown>
  trainer: string
  trainerVersion: string
  declared: { seconds?: number; energyKwh?: number; hardware?: Hardware; metrics: Record<string, number> }
}

export interface ModelFile {
  path: string
  sizeBytes: number
  sha256: string | null
  contentType: string
}

export interface Member {
  userId: string
  role: 'reader' | 'maintainer'
  addedBy: string
  createdAt: string
}

/** What the filters of the list send to the API. */
/** A program that serves a model, as it said it is: what it runs on and how many calls it took are what it declared and what was counted. */
export interface ModelRuntime {
  name: string
  owner: string
  /** What it asked for (`latest` stays `latest`), and the numbers it serves now. */
  versions: (number | string)[]
  serves: number[]
  online: boolean
  left: boolean
  registeredAt: string
  lastSeenAt: string
  /** Only for the people who can edit the model. */
  hardware: { kind: string; gpus: number | null; memoryGb: number | null; gpuMemoryGb: number | null } | null
  maxCalls: number | null
  codeVersion: string | null
  calls: number | null
}

/** A call to a model: waiting for a program, being answered, done or failed. */
export interface ModelCall {
  id: string
  status: 'queued' | 'running' | 'done' | 'failed'
  version: number | null
  output: unknown
  error: string | null
  tookMs: number | null
}

export interface ModelFilters {
  q: string
  /** Only the models that a program serves right now. */
  online: boolean
  modality: Modality | null
  task: TaskType | null
  /** Only the models that give back this when they are tried. */
  output: Output | null
  sort: 'downloads' | 'likes' | 'updated'
}

export const NO_FILTERS: ModelFilters = { q: '', online: false, modality: null, task: null, output: null, sort: 'downloads' }

/** One metric of a task, as the platform defines it (`GET /api/metrics`). */
export interface Metric {
  id: string
  name: string
  /** Whether a higher value is better (an error is not). */
  higher: boolean
  primary: boolean
}

export interface Hardware {
  device: 'cpu' | 'gpu' | 'tpu' | 'other'
  cpu: string | null
  cpuCores: number | null
  ramGb: number | null
  gpus: { name: string; memoryGb: number | null }[]
  os: string | null
  runtime: string | null
}

/** How the predictions were made. `declared`: what the person who sent them says. `measured`: what the platform measured. */
export interface Inference {
  seconds: number | null
  /** The time for one item, once the items are counted. */
  msPerItem: number | null
  hardware: Hardware | null
  origin: 'declared' | 'measured'
}

export type EvaluationStatus = 'uploading' | 'pending' | 'running' | 'done' | 'failed' | 'stopped'

/**
 * How a version of a model performs on a part of a dataset. The platform computes every metric, from predictions:
 * `source` says where they come from (a person sent them, the platform called the model, or it ran it).
 */
export interface Evaluation {
  id: string
  version: number
  task: TaskType
  /** `owner/name`, only if the person who looks may read the dataset. */
  dataset: string | null
  datasetVersion: number | null
  split: string | null
  inputColumn: string | null
  targetColumn: string | null
  items: number | null
  /** Where the predictions come from. The platform computes the metrics in every case. */
  source: 'predictions' | 'endpoint' | 'inference' | 'declared'
  status: EvaluationStatus
  error: string | null
  /** The metrics this person sees: all of them for the people who can edit the model, the chosen ones for the others. */
  results: Record<string, number>
  hidden: number
  /** The metrics shown to the others. */
  shown: string[]
  note: string
  inference: Inference | null
  createdByUsername: string
  createdAt: string
  finishedAt: string | null
  /** The training whose model this scores: its truth is the answers of the people to the rows held out. */
  trainingJob: string | null
  /** The metric that stands as the summary of the version, if this evaluation holds it. */
  headline: string | null
  canEdit: boolean
}

/** A dataset a version was trained on; `dataset` is null when the reader may not be told which (a private one). */
export interface TrainedOn {
  dataset: string | null
  private: boolean
  /** Null for a link made before datasets had versions. */
  version: number | null
  split: string | null
  task: string | null
  /** The annotation (a task of the dataset) whose answers it was trained on, when the version says so. */
  annotation: string | null
  rows: number | null
  role: string
}

/** A version trained on a dataset, seen from the dataset. */
export interface TrainedOnDataset {
  model: string
  version: number
  label: string | null
  description: string
  tasks: string[]
  datasetVersion: number | null
  split: string | null
  task: string | null
  annotation: string | null
  rows: number | null
  role: string
  createdAt: string
}

export interface Headline {
  evaluation: string
  metric: string
  value: number
  task: string
  source: Evaluation['source']
}

/** A name that points to a version of a model (`production`); `latest` is kept by the platform and nobody moves it. */
export interface Alias {
  name: string
  version: number
  automatic: boolean
  setBy: string | null
  setAt: string | null
}

/** One move of an alias: who, when, from which version to which. */
export interface AliasMove {
  alias: string
  action: 'set' | 'removed'
  from: number | null
  to: number | null
  by: string
  at: string
}
