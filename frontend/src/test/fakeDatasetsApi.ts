/**
 * The datasets and their tasks of annotation in memory, with the rules of the real API: what a person sees (a private
 * dataset that is not theirs is a 404), the filters and the pages of the list, the rows of a split, who may make a task
 * and change its labels, the answers (one per person and row, replaced when sent again), a closed task that refuses
 * answers, the progress. The screens are tested against it, the real backend against its own tests.
 */
import type { WireDataset, WirePage } from '@/features/datasets/api/wire'
import type { WireAnswer, WireColumnDescription, WireLabel, WireProgress, WirePlan, WirePreannotator, WireProposal, WireRun, WireSchemaColumn, WireTask, WireTrainer, WireTraining } from '@/features/datasets/annotation/api/wire'
import type { WireTaskSummary } from '@/features/annotations/api/wire'
import { Reply, type FakeUser } from './fakeFeedbackApi'

const T = '2026-11-01T09:00:00Z'
const fail = (status: number, detail: string) => new Reply(status, { detail })

const TEXTUAL = ['classification', 'ner', 'qa', 'text_to_text']
const PREFERENCE = ['preference']
const TABULAR = ['row_label', 'regression', 'cell_review']
const COLUMNAR = ['column_schema']
const GEOMETRIC = ['image_detection', 'image_segmentation', 'image_polyline']
const RATING = ['image_rating', 'audio_rating', 'video_rating', 'timeseries_rating']
const PICTURES = ['image_classification', 'image_caption', 'image_vqa', ...GEOMETRIC, 'image_keypoints', 'image_rating']
const REGIONAL = ['audio_segments', 'audio_transcription', 'video_segments', 'timeseries_segments']
const TIMED = ['audio_classification', 'audio_caption', 'video_classification', 'video_caption', 'timeseries_classification', 'timeseries_caption', ...REGIONAL, 'video_tracking', 'audio_rating', 'video_rating', 'timeseries_rating']
const CHOOSING = ['image_classification', 'audio_classification', 'video_classification', 'timeseries_classification']
const CAPTIONING = ['image_caption', 'audio_caption', 'video_caption', 'timeseries_caption']
/** The tasks whose rows are not rows of a table: images, sounds, videos, series. */
const IMAGES = [...PICTURES, ...TIMED]

/** What a task keeps besides its labels: the column of its text, or the scale of a regression. */
const configOf = (task: SeedTask): Record<string, unknown> =>
  task.type === 'regression' || RATING.includes(task.type ?? '') ? { step: 1, unit: null, min_label: null, max_label: null, ...task.scale }
    : CHOOSING.includes(task.type ?? '') ? { multiple: task.multiple ?? false }
      : REGIONAL.includes(task.type ?? '') ? { tracks: task.tracks ?? ['Track 1'] }
      : GEOMETRIC.includes(task.type ?? '') ? { max_points: task.maxPoints ?? 500 }
      : task.type === 'preference' ? { prompt_column: task.promptColumn ?? null, output_columns: task.outputColumns ?? [], criteria: task.criteria ?? [], instruction: task.instruction ?? '' }
      : [...TABULAR, ...COLUMNAR, ...IMAGES].includes(task.type ?? '') ? {} : { text_column: task.textColumn ?? 'text', ...(task.type === 'text_to_text' ? { reference_column: task.referenceColumn ?? null, instruction: task.instruction ?? '', max_answers: task.maxAnswers ?? 1 } : {}) }

const scaleError = (s: { min?: unknown; max?: unknown; step?: unknown } | undefined) =>
  !s || typeof s.min !== 'number' || typeof s.max !== 'number' || s.min >= s.max || ((s.step ?? 1) as number) <= 0 ? 'The scale is not valid' : null

/** Missing values come last, whichever way a column is sorted. */
const missing = (v: unknown) => v === null || v === undefined || ['', 'null', 'NaN', 'n/a'].includes(String(v))

/** A column of the schema of reference, as the server holds it: the files say its name and type, people say the rest. */
const schemaColumn = (s: StoredDataset, name: string, dtype: string, position: number): WireSchemaColumn => ({
  id: `col-${name}`, position, name, dtype, value_type: 'text', formats: [], unit: null, description: '', role: null, is_row_key: false, ...s.schema[name],
})

/** A label as the server holds it: what only an extraction has takes the defaults for the other tasks. */
const labelOf = (id: string, position: number, l: Partial<WireLabel> & { name: string }): WireLabel => ({
  id, position, description: '', kind: 'entity', value_type: 'text', formats: [], examples: [], ...l,
})

/** The same syntax as `format.ts`: dates `YYYY MM DD HH mm ss`, others `D` a digit, `A` a letter, `X` either, `+` one or more. */
function matchesFormats(value: string, formats: string[], type: string) {
  if (!formats.length) return true
  return formats.some((f) => {
    let re = ''
    for (let i = 0; i < f.length; i++) {
      const m = type === 'date' ? /^(YYYY|YY|MM|DD|HH|mm|ss)/.exec(f.slice(i)) : null
      if (m) { re += m[0] === 'YYYY' ? '\\d{4}' : '\\d{2}'; i += m[0].length - 1; continue }
      if (type !== 'date' && 'DAX'.includes(f[i])) {
        re += f[i] === 'D' ? '\\d' : f[i] === 'A' ? '[A-Za-z]' : '[A-Za-z0-9]'
        if (f[i + 1] === '+') { re += '+'; i++ }
        continue
      }
      re += f[i].replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    }
    return new RegExp(`^${re}$`).test(value.trim())
  })
}

export interface SeedDataset {
  owner: string
  name: string
  description?: string
  modality?: WireDataset['modality']
  visibility?: 'public' | 'private'
  downloads?: number
  likes?: number
  tags?: string[]
  /** The columns, and the rows of each split (an array of cells per row). */
  columns?: string[]
  splits?: Record<string, unknown[][]>
}

export interface SeedTask {
  dataset: string
  name: string
  type?: 'classification' | 'ner' | 'qa' | 'row_label' | 'regression' | 'cell_review' | 'column_schema' | 'image_classification' | 'image_caption' | 'image_vqa' | 'image_detection' | 'image_segmentation' | 'image_polyline' | 'image_keypoints' | 'image_rating' | 'audio_rating' | 'video_rating' | 'timeseries_rating' | 'text_to_text' | 'preference' | 'audio_classification' | 'audio_caption' | 'video_classification' | 'video_caption' | 'timeseries_classification' | 'timeseries_caption' | 'audio_segments' | 'audio_transcription' | 'video_segments' | 'video_tracking' | 'timeseries_segments'
  /** A text to text task: what is asked, the column to compare with, and how many texts a row takes. */
  instruction?: string
  referenceColumn?: string
  maxAnswers?: number
  /** A preference: the column of the prompt, the two columns of outputs, the criteria to tick. */
  promptColumn?: string
  outputColumns?: string[]
  criteria?: string[]
  /** A classification of images: an image may have several labels. */
  multiple?: boolean
  maxPoints?: number
  tracks?: string[]
  /** A regression: the numbers that may be given. */
  scale?: { min: number; max: number; step?: number; unit?: string; min_label?: string; max_label?: string }
  labels?: string[]
  textColumn?: string
  status?: 'open' | 'closed'
  createdBy?: string
}

interface StoredDataset { wire: WireDataset; rows: Record<string, unknown[][]>; /** What was said of the columns: the schema of reference. */ schema: Record<string, Partial<WireSchemaColumn>> }
type Payload = WireProposal['payload']
interface StoredProposal { id: string; run_id: string; split: string; row_index: number; payload: Payload; confidence: number | null; status: 'active' | 'superseded' }
interface StoredDecision { proposal_id: string; run_id: string; annotator: string; confidence?: number | null; outcome: 'accepted' | 'edited' | 'rejected'; model: string; version: string; edit_score: number | null; decision_ms: number | null }
interface StoredTask {
  wire: WireTask
  answers: Map<string, WireAnswer>
  /** The descriptions of the columns, by person and column. */
  columns: Map<string, WireColumnDescription>
  /** The proposals of models, apart from the answers, and what people decided of them (never changed). */
  runs: WireRun[]
  proposals: StoredProposal[]
  decisions: StoredDecision[]
}

/** What counts when a proposal and an answer are compared: a reason is a comment, not a correction. */
const canon = (p: Payload) => JSON.stringify({
  label: p.label_id ?? null, value: p.value ?? null,
  spans: (p.spans ?? []).map((x) => [x.start, x.end, x.label_id, x.value ?? '']).sort(),
  pairs: (p.pairs ?? []).map((x) => [x.question.trim(), (x.answer ?? '').trim()]),
  cells: (p.cells ?? []).map((x) => [x.column, x.issue_label_id, x.corrected_value ?? '']).sort(),
  labels: [...(p.labels ?? [])].sort(), captions: (p.captions ?? []).map((c) => c.trim()),
  objects: (p.objects ?? []).map((o) => [o.label_id, o.points.map(([x, y]) => [Math.round(x * 1e6), Math.round(y * 1e6)])]).sort(),
  keypoints: (p.keypoints ?? []).map((k) => [k.instance, k.label_id, Math.round(k.x * 1e6), Math.round(k.y * 1e6), !!k.occluded]).sort(),
  tracks: (p.tracks ?? []).map((x) => [x.label_id, x.keyframes.map((k) => [Number(k.t), k.box, !!k.outside])]),
  regions: (p.regions ?? []).map((r) => [Number(r.start), Number(r.end), r.track ?? 0, [...(r.label_ids ?? [])].sort(), (r.text ?? '').trim()]).sort(),
})

export interface FakeDatasetsApi {
  handle: (url: string, init?: RequestInit) => Reply | undefined
  datasets: StoredDataset[]
  tasks: StoredTask[]
  /** Opens a run of a model on a task, and puts proposals in it: what a script would send. */
  addRun: (taskId: string, run: { model: string; version?: string; status?: WireRun['status'] }) => WireRun
  addProposal: (runId: string, split: string, rowIndex: number, payload: Payload, confidence?: number | null) => WireProposal
  /** Answers a call instead of the server (a failure, a slow call...): nothing, and the server answers as it should. */
  intercept: ((url: string, init?: RequestInit) => Reply | undefined) | null
  /** A preannotator that outlines from a click: is it there, the polygon it gives (or why it fails), and the calls it got. */
  outliner: { available: boolean; polygon: [number, number][]; error?: { status: number; detail: string }; calls: Record<string, unknown>[] }
  /** Makes a task, as the server would hold it. */
  addTask: (seed: SeedTask) => WireTask
  /** A preannotator that registered itself. */
  addPreannotator: (seed: SeedPreannotator) => WirePreannotator
  preannotators: WirePreannotator[]
  /** The trainers that registered themselves, and the trainings given to them. */
  trainers: WireTrainer[]
  trainings: WireTraining[]
  addTrainer: (seed: SeedTrainer) => WireTrainer
  /** A training, as the server holds it: what a trainer would have made of a job (its progress, its end). */
  addTraining: (taskId: string, seed: Partial<WireTraining> & { trainer: string }) => WireTraining
  /** What a training would learn from: set by the test, and the ways to hold out rows that were asked. */
  plan: WirePlan
  planCalls: Record<string, unknown>[]
  /** The rows of a run given to a preannotator that failed, with why. */
  failures: Map<string, { split: string; row_index: number; tries: number; message: string }[]>
}

export interface SeedTrainer {
  owner?: string
  name: string
  version?: string
  taskTypes?: string[]
  online?: boolean
  gpus?: number
  maxJobs?: number
  params?: WireTrainer['params']
}

export interface SeedPreannotator {
  owner?: string
  name: string
  version?: string
  taskTypes?: string[]
  online?: boolean
  shared?: boolean
  description?: string
  params?: WirePreannotator['params']
  maxBatch?: number
}

let counter = 0
const uuid = () => `00000000-0000-4000-8000-${String(++counter).padStart(12, '0')}`

const DEFAULT_ROWS = [
  ['Un chef-d’œuvre, je recommande !', 'positive'], ['Scénario faible et trop long.', 'negative'], ['Belle photographie, rythme inégal.', 'positive'],
]

const build = (seed: SeedDataset): StoredDataset => {
  const splits = seed.splits ?? { train: DEFAULT_ROWS }
  const columns = seed.columns ?? ['text', 'label']
  const rows = Object.values(splits).reduce((sum, r) => sum + r.length, 0)
  return {
    rows: splits,
    schema: {},
    wire: {
      id: uuid(), owner: seed.owner, name: seed.name, description: seed.description ?? '', modality: seed.modality ?? 'text', language: 'fr', license: 'mit',
      tags: seed.tags ?? [], visibility: seed.visibility ?? 'public', allow_external_preannotators: false, allow_external_trainers: false, downloads: seed.downloads ?? 0, likes: seed.likes ?? 0, liked: false, version: 1, rows,
      size_bytes: 3 * 1024 ** 2, created_by: 'u-0', created_by_username: seed.owner, created_at: T, updated_at: T, card: '# Card', can_edit: false,
      processing: null, splits: Object.entries(splits).map(([name, r]) => ({ name, rows: r.length, files: 1 })), columns: columns.map((name) => ({ name, dtype: 'string' })),
    },
  }
}

export function createFakeDatasetsApi(user: FakeUser | null, seed: SeedDataset[] = [], tasks: SeedTask[] = []): FakeDatasetsApi {
  const datasets = seed.map(build)
  const stored: StoredTask[] = []
  const api: FakeDatasetsApi = {
    handle, datasets, tasks: stored, intercept: null, outliner: { available: false, polygon: [[0.2, 0.2], [0.6, 0.2], [0.6, 0.7], [0.2, 0.7]], calls: [] }, preannotators: [], failures: new Map(), trainers: [], trainings: [], planCalls: [],
    plan: { version: 1, train_rows: 6, held_out_rows: 2, labels: { positive: 3, negative: 3 }, too_few: [], holdout: { split: 'test' }, problems: [] },
    addTrainer: (seed) => {
      const p: WireTrainer = {
        owner: seed.owner ?? 'ada', name: seed.name, version: seed.version ?? '1.0', description: '', task_types: seed.taskTypes ?? ['classification'], modalities: [], languages: [],
        hardware: { kind: seed.gpus ? 'gpu' : 'cpu', memory_gb: 16, gpus: seed.gpus ?? 0, gpu_memory_gb: seed.gpus ? 24 : null }, max_jobs: seed.maxJobs ?? 1, max_rows: null, params: seed.params ?? [], shared: false,
        online: seed.online ?? true, left: false, registered_at: T, last_seen_at: T,
      }
      api.trainers.push(p)
      return p
    },
    addTraining: (taskId, seed) => {
      const job: WireTraining = {
        id: uuid(), task_id: taskId, status: 'running', trainer_version: '1.0', params: {}, holdout: { split: 'test' }, train_rows: 6, held_out_rows: 2, labels: {}, dataset_version: 1, step: '', progress: null, history: [], declared_metrics: {}, logs: [],
        error: null, model: 'ada/reviews-sentiment', version: null, evaluation: null, declared: {}, trainer_online: true, started_by: 'ada', created_at: T, started_at: T, updated_at: T, ...seed,
      }
      api.trainings.unshift(job)
      return job
    },
    addPreannotator: (seed) => {
      const p: WirePreannotator = {
        owner: seed.owner ?? 'ada', name: seed.name, version: seed.version ?? '1.0', description: seed.description ?? '', task_types: seed.taskTypes ?? ['classification'], modalities: [], languages: [],
        max_batch: seed.maxBatch ?? 100, params: seed.params ?? [], shared: seed.shared ?? false, interactive: false, online: seed.online ?? true, left: false, registered_at: T, last_seen_at: T,
      }
      api.preannotators.push(p)
      return p
    },
    addRun: (taskId, input) => {
      const run: WireRun = { id: uuid(), task_id: taskId, status: input.status ?? 'running', model: input.model, version: input.version ?? '', expected: null, params: {}, started_by_username: 'ada', created_at: T, updated_at: T, proposals: 0, active: 0, accepted: 0, edited: 0, rejected: 0, can_edit: false }
      stored.find((t) => t.wire.id === taskId)!.runs.unshift(run)
      return run
    },
    addProposal: (runId, split, rowIndex, payload, confidence = null) => {
      const task = stored.find((t) => t.runs.some((r) => r.id === runId))!
      task.proposals.filter((p) => p.split === split && p.row_index === rowIndex && p.status === 'active').forEach((p) => { p.status = 'superseded' })
      const proposal: StoredProposal = { id: uuid(), run_id: runId, split, row_index: rowIndex, payload, confidence, status: 'active' }
      task.proposals.push(proposal)
      return { id: proposal.id, run_id: runId, confidence, payload }
    },
    addTask: (task) => {
      const found = datasets.find((s) => `${s.wire.owner}/${s.wire.name}` === task.dataset)!
      const wire: WireTask = {
        id: uuid(), dataset: task.dataset, name: task.name, type: task.type ?? 'classification', status: task.status ?? 'open', config: configOf(task),
        labels: (task.type === 'preference' ? ['A', 'B', 'tie'] : (task.labels ?? [])).map((name, position) => labelOf(uuid(), position, { name })), created_by_username: task.createdBy ?? found.wire.owner,
        created_at: T, can_edit: false, can_annotate: true,
      }
      stored.push({ wire, answers: new Map(), columns: new Map(), runs: [], proposals: [], decisions: [] })
      return wire
    },
  }
  tasks.forEach(api.addTask)

  const canSee = (s: StoredDataset) => s.wire.visibility === 'public' || (!!user && (s.wire.owner === user.username || user.is_admin))
  const canEdit = (s: StoredDataset) => !!user && (s.wire.owner === user.username || user.is_admin)
  const find = (owner: string, name: string) => datasets.find((s) => s.wire.owner === owner && s.wire.name === name)
  const datasetOf = (t: StoredTask) => find(...(t.wire.dataset.split('/') as [string, string]))!
  const view = (s: StoredDataset): WireDataset => ({ ...s.wire, can_edit: canEdit(s) })
  const taskView = (t: StoredTask): WireTask => ({ ...t.wire, can_edit: canEdit(datasetOf(t)), can_annotate: !!user && t.wire.status === 'open' })
  const visibleTask = (id: string) => {
    const t = stored.find((x) => x.wire.id === id)
    return t && canSee(datasetOf(t)) ? t : undefined
  }
  const splitsOf = (s: StoredDataset) => Object.keys(s.rows)
  const pick = (s: StoredDataset, wanted: string | null) => (wanted && s.rows[wanted] ? wanted : splitsOf(s).includes('train') ? 'train' : splitsOf(s)[0])
  /** The two outputs of a row (task order), and which one is shown first: A on the even rows, B on the odd ones. */
  const preferenceOf = (t: StoredTask, s: StoredDataset, row: unknown[], index: number) => ({ outputs: ((t.wire.config as { output_columns: string[] }).output_columns).map((c) => cellOf(s, row, c)), shown_first: index % 2 ? 'B' : 'A' })
  const referenceOf = (t: StoredTask, s: StoredDataset, row: unknown[]) => {
    const column = (t.wire.config as { reference_column?: string | null }).reference_column
    return column ? String(row[s.wire.columns!.findIndex((c) => c.name === column)] ?? '') : null
  }
  const cellOf = (s: StoredDataset, row: unknown[], column: string | null | undefined) => (column ? String(row[s.wire.columns!.findIndex((c) => c.name === column)] ?? '') : '')
  const textOf = (t: StoredTask, s: StoredDataset, row: unknown[]) => t.wire.type === 'preference' ? cellOf(s, row, (t.wire.config as { prompt_column?: string | null }).prompt_column) : String(row[s.wire.columns!.findIndex((c) => c.name === (t.wire.config as { text_column: string }).text_column)] ?? '')

  function handle(url: string, init: RequestInit = {}): Reply | undefined {
    const instead = api.intercept?.(url, init)
    if (instead) return instead
    const method = (init.method ?? 'GET').toUpperCase()
    const [path, query = ''] = url.split('?')
    const params = new URLSearchParams(query)
    const body = () => JSON.parse(String(init.body)) as Record<string, any> // eslint-disable-line @typescript-eslint/no-explicit-any
    if (!['/api/datasets', '/api/tasks', '/api/preannotations', '/api/proposals', '/api/preannotators', '/api/trainers', '/api/trainings'].some((p) => path.startsWith(p))) return undefined
    if (!user) return fail(401, 'Not authenticated')

    // Every task I can see, with how far people got: what `GET /api/tasks` gives (the contract the screen was written against).
    if (path === '/api/tasks' && method === 'GET') {
      const progressOf = (t: StoredTask): WireTaskSummary['progress'] => {
        const mine = [...t.answers.values()].filter((a) => a.status === 'submitted').length
        return { total: Object.values(datasetOf(t).rows).reduce((sum, r) => sum + r.length, 0), mine_submitted: mine, annotators: t.answers.size ? 1 : 0 }
      }
      const q = params.get('q')?.trim().toLowerCase()
      const rank = (t: StoredTask) => progressOf(t).mine_submitted
      const statusOf = (t: StoredTask) => { const p = progressOf(t); return t.wire.status === 'closed' ? 'closed' : p.mine_submitted <= 0 ? 'todo' : p.total > 0 && p.mine_submitted >= p.total ? 'done' : 'doing' }
      const found = stored
        .filter((t) => canSee(datasetOf(t)))
        .filter((t) => !q || `${t.wire.name} ${t.wire.dataset}`.toLowerCase().includes(q))
        .filter((t) => !params.get('type') || t.wire.type === params.get('type'))
        .filter((t) => !params.get('dataset') || t.wire.dataset === params.get('dataset'))
        .filter((t) => !params.get('status') || statusOf(t) === params.get('status'))
        .filter((t) => params.get('mine') !== 'true' || t.wire.created_by_username === user.username)
        .sort((a, b) => (params.get('sort') === 'progress' ? rank(a) - rank(b) : b.wire.created_at.localeCompare(a.wire.created_at)))
      const limit = Number(params.get('limit') ?? 12)
      const offset = Number(params.get('offset') ?? 0)
      const page: WirePage<WireTaskSummary> = { items: found.slice(offset, offset + limit).map((t) => ({ ...taskView(t), progress: progressOf(t) })), total: found.length, limit, offset }
      return new Reply(200, page)
    }

    const outlined = path.match(/^\/api\/tasks\/([^/]+)\/(interactive|rows\/[^/]+\/\d+\/suggest)$/)
    if (outlined) {
      if (outlined[2] === 'interactive') return new Reply(200, { available: api.outliner.available, preannotator: api.outliner.available ? 'ada/sam' : null })
      if (!api.outliner.available) return fail(409, 'No preannotator that is there can outline this task from a click: start one, or draw by hand')
      api.outliner.calls.push(body())
      if (api.outliner.error) return fail(api.outliner.error.status, api.outliner.error.detail)
      return new Reply(200, { points: api.outliner.polygon, label_id: body().label_id ?? null, preannotator: 'ada/sam' })
    }

    if (path === '/api/trainers' && method === 'GET') {
      const type = params.get('task_type')
      return new Reply(200, api.trainers.filter((p) => !type || p.task_types.includes(type)))
    }
    const training = path.match(/^\/api\/tasks\/([^/]+)\/trainings(\/plan)?$/)
    if (training) {
      const [, taskId, plan] = training
      if (plan && method === 'POST') { api.planCalls.push(init.body ? body() : {}); return new Reply(200, api.plan) }
      if (method === 'GET') return new Reply(200, api.trainings.filter((j) => j.task_id === taskId))
      if (method === 'POST') {
        const given = body()
        const trainer = api.trainers.find((p) => `${p.owner}/${p.name}` === given.trainer)
        if (!trainer) return fail(404, 'This trainer does not exist')
        if (given.trainer.split('/')[0] !== datasetOf(stored.find((x) => x.wire.id === taskId)!).wire.owner && !datasetOf(stored.find((x) => x.wire.id === taskId)!).wire.allow_external_trainers) return fail(403, 'The rows and the answers of this dataset do not go to a trainer run by somebody else: its owner may allow it in its settings')
        if (api.trainings.some((j) => j.task_id === taskId && (j.status === 'queued' || j.status === 'running'))) return fail(409, 'A training of this task is already going on')
        const job = api.addTraining(taskId, { trainer: given.trainer, trainer_version: trainer.version, status: 'queued', params: given.params ?? {}, holdout: given.holdout ?? {}, model: given.model ? `ada/${given.model}` : 'ada/reviews-sentiment', started_at: null, retrain_after: given.retrain_after ?? null })
        return new Reply(201, job)
      }
    }
    const stopping = path.match(/^\/api\/trainings\/([^/]+)\/stop$/)
    if (stopping && method === 'POST') {
      const job = api.trainings.find((j) => j.id === stopping[1])
      if (!job) return fail(404, 'This training does not exist')
      job.status = 'stopped'
      return new Reply(200, job)
    }

    if (path === '/api/preannotators' && method === 'GET') {
      const type = params.get('task_type')
      return new Reply(200, api.preannotators.filter((p) => !type || p.task_types.includes(type)))
    }

    if (path === '/api/datasets' && method === 'GET') {
      const limit = Number(params.get('limit') ?? 12)
      const offset = Number(params.get('offset') ?? 0)
      const q = (params.get('q') ?? '').toLowerCase()
      const sort = params.get('sort') ?? 'downloads'
      const found = datasets
        .filter(canSee)
        .map(view)
        .filter((d) => (!q || `${d.owner}/${d.name} ${d.description} ${d.tags.join(' ')}`.toLowerCase().includes(q)) && (!params.get('modality') || d.modality === params.get('modality')))
        .sort((a, b) => (sort === 'likes' ? b.likes - a.likes : sort === 'updated' ? b.updated_at.localeCompare(a.updated_at) : b.downloads - a.downloads))
      const page: WirePage<WireDataset> = { items: found.slice(offset, offset + limit), total: found.length, limit, offset }
      return new Reply(200, page)
    }

    const one = path.match(/^\/api\/datasets\/([^/]+)\/([^/]+)(\/.*)?$/)
    if (one) {
      const s = find(decodeURIComponent(one[1]), decodeURIComponent(one[2]))
      // A dataset that is private and not yours does not exist, as far as you can tell.
      if (!s || !canSee(s)) return fail(404, 'This dataset does not exist')
      const rest = one[3] ?? ''
      if (rest === '/like' && (method === 'PUT' || method === 'DELETE')) {
        if (!user) return fail(401, 'Not authenticated')
        const like = method === 'PUT'
        if (like !== s.wire.liked) s.wire.likes += like ? 1 : -1
        s.wire.liked = like
        return new Reply(200, { liked: like, likes: s.wire.likes })
      }
      if (rest === '' && method === 'PATCH') {
        if (!canEdit(s)) return fail(403, 'You cannot change this dataset')
        Object.assign(s.wire, body())
        return new Reply(200, view(s))
      }
      if (rest === '') return new Reply(200, view(s))
      if (rest === '/files' && method === 'GET') {
        // One file for each split: the seeded rows stand for the files of the version.
        return new Reply(200, splitsOf(s).map((split) => ({ path: `data/${split}`, size_bytes: 1024, sha256: null, content_type: 'text/csv', split, rows: s.rows[split].length, columnar: false })))
      }
      if (rest === '/rows') {
        const split = pick(s, params.get('split'))
        const limit = Number(params.get('limit') ?? 10)
        const offset = Number(params.get('offset') ?? 0)
        const all = s.rows[split] ?? []
        return new Reply(200, { split, splits: splitsOf(s), columns: s.wire.columns, rows: all.slice(offset, offset + limit), total: all.length, limit, offset })
      }
      if (rest === '/schema' && method === 'GET') {
        const columns = s.wire.columns!.map((c, position) => schemaColumn(s, c.name, c.dtype, position))
        return new Reply(200, { version: 1, columns, null_tokens: ['', 'null', 'NaN', 'n/a'], can_edit: canEdit(s) })
      }
      if (rest === '/tasks' && method === 'GET') return new Reply(200, stored.filter((t) => datasetOf(t) === s).map(taskView))
      if (rest === '/tasks' && method === 'POST') {
        if (!canEdit(s)) return fail(403, 'You cannot change this dataset')
        const data = body()
        if (IMAGES.includes(data.type) && s.wire.modality !== String(data.type).split('_')[0]) return fail(422, 'A task needs a dataset of its modality')
        if (!IMAGES.includes(data.type) && ['image', 'audio', 'video', 'timeseries'].includes(s.wire.modality as string)) return fail(422, 'A dataset of media is annotated with tasks on media')
        if (TEXTUAL.includes(data.type) && !s.wire.columns!.some((c) => c.name === data.text_column)) return fail(422, `The dataset has no column '${data.text_column}'`)
        if (![...TEXTUAL, ...PREFERENCE, ...TABULAR, ...COLUMNAR, ...IMAGES].includes(data.type)) return fail(422, 'Unknown kind of task')
        if (data.type === 'preference') {
          const names = s.wire.columns!.map((c) => c.name)
          const outputs = (data.output_columns ?? []) as string[]
          if (outputs.length !== 2 || outputs[0] === outputs[1] || !outputs.every((c) => names.includes(c))) return fail(422, 'A preference compares two different columns of the dataset')
          if (data.prompt_column && (!names.includes(data.prompt_column) || outputs.includes(data.prompt_column))) return fail(422, 'The prompt is a column of its own')
          if (data.text_column || data.labels?.length) return fail(422, 'A preference has no text column and no labels')
        }
        if (['qa', 'regression', 'image_vqa', 'text_to_text', ...CAPTIONING, ...RATING].includes(data.type) && data.labels?.length) return fail(422, 'A task of this kind has no labels')
        if (['row_label', 'cell_review', 'column_schema', ...CHOOSING, ...GEOMETRIC, 'image_keypoints', 'audio_segments', 'video_segments', 'video_tracking', 'timeseries_segments'].includes(data.type) && !data.labels?.length) return fail(422, 'A task of this kind needs labels')
        if (data.max_points !== undefined && (!GEOMETRIC.includes(data.type) || data.max_points < 3 || data.max_points > 5000)) return fail(422, 'A shape has between 3 and 5000 points at most')
        if (data.multiple && !CHOOSING.includes(data.type)) return fail(422, 'Only a classification of images can allow several labels')
        if ([...TABULAR, ...COLUMNAR, ...IMAGES].includes(data.type) && data.text_column) return fail(422, 'A task on a table has no text column')
        if ((data.type === 'regression' || RATING.includes(data.type)) && scaleError(data.scale)) return fail(422, 'The scale is not valid')
        const wire = api.addTask({ dataset: `${s.wire.owner}/${s.wire.name}`, name: data.name, type: data.type, textColumn: data.text_column, instruction: data.instruction, referenceColumn: data.reference_column, promptColumn: data.prompt_column, outputColumns: data.output_columns, criteria: data.criteria, maxAnswers: data.max_answers, multiple: data.multiple, maxPoints: data.max_points, tracks: data.tracks, scale: data.scale && { ...data.scale, min_label: data.scale.min_label ?? null, max_label: data.scale.max_label ?? null }, labels: [], createdBy: user.username })
        const task = stored.find((t) => t.wire.id === wire.id)!
        if (data.type !== 'preference') task.wire.labels = (data.labels as (Partial<WireLabel> & { name: string })[]).map((l, position) => labelOf(uuid(), position, l))
        return new Reply(201, taskView(task))
      }
      return undefined
    }

    const counted = (t: StoredTask, r: WireRun): WireRun => {
      const mine = t.proposals.filter((p) => p.run_id === r.id)
      const decided = t.decisions.filter((d) => d.run_id === r.id)
      return { ...r, can_edit: canEdit(datasetOf(t)), proposals: mine.length, active: mine.filter((p) => p.status === 'active').length, accepted: decided.filter((d) => d.outcome === 'accepted').length, edited: decided.filter((d) => d.outcome === 'edited').length, rejected: decided.filter((d) => d.outcome === 'rejected').length }
    }
    const asProposal = (p: StoredProposal): WireProposal => ({ id: p.id, run_id: p.run_id, confidence: p.confidence, payload: p.payload })
    const decide = (t: StoredTask, p: StoredProposal, outcome: StoredDecision['outcome'], editScore: number | null, ms: number | null) => {
      const run = t.runs.find((r) => r.id === p.run_id)!
      t.decisions.push({ proposal_id: p.id, run_id: p.run_id, annotator: user!.username, confidence: p.confidence, outcome, model: run.model, version: run.version, edit_score: editScore, decision_ms: ms })
    }
    const decidedBy = (t: StoredTask, p: StoredProposal) => t.decisions.some((d) => d.proposal_id === p.id && d.annotator === user!.username)

    const proposalRoute = path.match(/^\/api\/proposals\/([^/]+)\/(accept|reject)$/)
    if (proposalRoute) {
      const owner = stored.find((t) => t.proposals.some((p) => p.id === proposalRoute[1]))
      const proposal = owner?.proposals.find((p) => p.id === proposalRoute[1])
      if (!owner || !proposal || !visibleTask(owner.wire.id)) return fail(404, 'This proposal does not exist')
      if (owner.wire.status === 'closed') return fail(409, 'This task is closed')
      if (decidedBy(owner, proposal)) return fail(409, 'You already decided on this proposal: a decision does not change')
      const data = init.body ? body() : {}
      if (proposalRoute[2] === 'reject') {
        decide(owner, proposal, 'rejected', null, data.decision_ms ?? null)
        return new Reply(200, { proposal_id: proposal.id, outcome: 'rejected' })
      }
      const p = proposal.payload
      const answer: WireAnswer = {
        split: proposal.split, row_index: proposal.row_index, status: 'submitted', source: 'human', origin: 'model_accepted', proposal_id: proposal.id, label_id: p.label_id ?? null, reason: p.reason ?? null, value: p.value ?? null, version_number: 1, updated_at: `2026-11-02T09:00:${String(owner.answers.size).padStart(2, '0')}Z`,
        spans: (p.spans ?? []).map((x) => ({ label_id: x.label_id, start: x.start, end: x.end, text: '', value: x.value ?? null, reason: x.reason ?? null })),
        pairs: (p.pairs ?? []).map((x) => ({ question: x.question, answer: x.answer ?? '', answer_span: x.answer_span ?? null, sources: [], reason: x.reason ?? null })),
        warnings: [], cells: (p.cells ?? []).map((x, i) => ({ column: x.column, position: i, issue_label_id: x.issue_label_id, original_value: null, corrected_value: x.corrected_value ?? null, reason: x.reason ?? null })), cell_warnings: [], labels: p.labels ?? [], captions: p.captions ?? [], criteria: [], shown_first: null, objects: [], keypoints: [], regions: [], tracks: [],
      }
      owner.answers.set(`${proposal.split}/${proposal.row_index}`, answer)
      decide(owner, proposal, 'accepted', 0, data.decision_ms ?? null)
      return new Reply(200, answer)
    }
    const runRoute = path.match(/^\/api\/preannotations\/([^/]+)(\/proposals|\/failures)?$/)
    if (runRoute) {
      const owner = stored.find((t) => t.runs.some((r) => r.id === runRoute[1] && r.status !== 'deleted'))
      const run = owner?.runs.find((r) => r.id === runRoute[1])
      if (!owner || !run || !visibleTask(owner.wire.id)) return fail(404, 'This run does not exist')
      if (!owner.wire.can_annotate) return fail(403, 'You cannot do this')
      if (method !== 'GET' && !canEdit(datasetOf(owner))) return fail(403, 'You cannot do this')
      if (runRoute[2] === '/failures') return new Reply(200, api.failures.get(run.id) ?? [])
      if (runRoute[2]) {
        if (run.status !== 'running') return fail(409, 'This run takes no more proposals: resume it first')
        const items = body().items as { split: string; row_index: number; payload: Payload; confidence?: number | null }[]
        let created = 0
        let replaced = 0
        for (const item of items) {
          const known = owner.proposals.find((p) => p.run_id === run.id && p.split === item.split && p.row_index === item.row_index)
          if (known) { known.payload = item.payload; known.confidence = item.confidence ?? null; replaced++ } else { api.addProposal(run.id, item.split, item.row_index, item.payload, item.confidence ?? null); created++ }
        }
        return new Reply(200, { created, replaced, skipped: 0, rejected: [] })
      }
      if (method === 'DELETE') { owner.proposals = owner.proposals.filter((p) => p.run_id !== run.id); run.status = 'deleted'; return new Reply(204) }
      if (method === 'PATCH') run.status = body().status
      return new Reply(200, counted(owner, run))
    }

    const route = path.match(/^\/api\/tasks\/([^/]+)(\/.*)?$/)
    if (!route) return undefined
    const task = visibleTask(route[1])
    if (!task) return fail(404, 'This task does not exist')
    const dataset = datasetOf(task)
    const rest = route[2] ?? ''

    /** The proposal shown on a row: the active one, when I have neither answered nor decided on it. */
    let minConfidence: number | null = null  // what the request in hand hides
    const proposalOf = (t: StoredTask, split: string, index: number): WireProposal | null => {
      const found = t.proposals.find((p) => p.split === split && p.row_index === index && p.status === 'active')
      if (found && minConfidence && found.confidence !== null && found.confidence < minConfidence) return null
      return found && !t.answers.has(`${split}/${index}`) && !decidedBy(t, found) && t.wire.can_annotate !== false ? asProposal(found) : null
    }


    if (rest === '/preannotations' || rest === '/preannotations/stats') {
      if (!task.wire.can_annotate && !canEdit(dataset)) return fail(403, 'You cannot do this')
      if (rest === '/preannotations' && method === 'POST') {
        if (!canEdit(dataset)) return fail(403, 'You cannot do this')
        const data = body()
        const given = data.preannotator as string | undefined
        if (given && given.split('/')[0] !== datasetOf(task).wire.owner && !datasetOf(task).wire.allow_external_preannotators) return fail(403, 'The rows of this dataset do not go to a preannotator run by somebody else: its owner may allow it in its settings')
        const run = api.addRun(task.wire.id, { model: data.trained ? data.trained.model : given ? given.split('/')[1] : data.model, version: data.trained ? String(data.trained.version) : given ? (api.preannotators.find((p) => `${p.owner}/${p.name}` === given)?.version ?? '') : (data.version ?? ''), status: given ? 'queued' : 'running' })
        run.expected = data.expected ?? null
        if (given) {
          const total = data.selection?.mode === 'sample' ? data.selection.size : 3
          Object.assign(run, { preannotator: given, params: data.params ?? {}, selection: { ...data.selection, total }, expected: total, queue: { todo: total, leased: 0, done: 0, failed: 0 }, preannotator_online: true })
        }
        return new Reply(201, counted(task, run))
      }
      if (rest === '/preannotations') return new Reply(200, task.runs.filter((r) => r.status !== 'deleted').map((r) => counted(task, r)))
      const mineOnly = !canEdit(dataset)
      const rows = task.decisions.filter((d) => !mineOnly || d.annotator === user.username)
      const keys = [...new Set(rows.map((d) => `${d.model}\n${d.version}`))].sort()
      return new Reply(200, {
        mine_only: mineOnly,
        models: keys.map((key) => {
          const [model, version] = key.split('\n')
          const own = rows.filter((d) => d.model === model && d.version === version)
          const n = (o: string) => own.filter((d) => d.outcome === o).length
          const edited = own.filter((d) => d.outcome === 'edited')
          return { model, version, decided: own.length, accepted: n('accepted'), edited: n('edited'), rejected: n('rejected'), accept_rate: n('accepted') / own.length, edit_rate: n('edited') / own.length, reject_rate: n('rejected') / own.length, score: (n('accepted') + n('edited') / 2) / own.length, mean_edit_score: edited.length ? edited.reduce((a, d) => a + (d.edit_score ?? 0), 0) / edited.length : null, mean_decision_ms: null, bands: [0, 1, 2, 3, 4].flatMap((b) => { const inBand = own.filter((d) => d.confidence != null && Math.min(4, Math.floor(d.confidence * 5)) === b); const k = (o: string) => inBand.filter((d) => d.outcome === o).length; return inBand.length ? [{ low: b / 5, high: (b + 1) / 5, decided: inBand.length, accepted: k('accepted'), edited: k('edited'), rejected: k('rejected'), accept_rate: k('accepted') / inBand.length }] : [] }) }
        }),
      })
    }
    if (rest === '') {
      if (method === 'GET') return new Reply(200, taskView(task))
      if (!canEdit(dataset)) return fail(403, 'You cannot change this task')
      if (method === 'DELETE') { stored.splice(stored.indexOf(task), 1); return new Reply(204) }
      const data = body()
      if (data.name) task.wire.name = data.name
      if (data.status) task.wire.status = data.status
      if (typeof data.instruction === 'string' && task.wire.type === 'text_to_text') task.wire.config = { ...task.wire.config, instruction: data.instruction }
      if (data.scale) {
        if (!(task.wire.type === 'regression' || RATING.includes(task.wire.type)) || scaleError(data.scale)) return fail(422, 'The scale is not valid')
        task.wire.config = { step: 1, unit: null, min_label: null, max_label: null, ...data.scale }
      }
      return new Reply(200, taskView(task))
    }

    const columnRoute = rest.match(/^\/columns(?:\/(summary)|\/([^/]+)(\/apply)?)?$/)
    if (columnRoute) {
      if (task.wire.type !== 'column_schema') return fail(422, 'Only a task that describes the columns has columns to describe')
      const schema = dataset.wire.columns!.map((c, position) => schemaColumn(dataset, c.name, c.dtype, position))
      if (columnRoute[2] === 'proposals' && method === 'GET') {
        const described = new Set([...task.columns.values()].filter((c) => c.annotator === user.username).map((c) => c.column))
        return new Reply(200, task.proposals.filter((p) => p.split === 'columns' && p.status === 'active' && !decidedBy(task, p) && !described.has(p.payload.column?.name ?? '')).map(asProposal))
      }
      if (!columnRoute[1] && !columnRoute[2]) return new Reply(200, [...task.columns.values()].filter((c) => c.annotator === user.username))
      if (columnRoute[1]) {
        if (!canEdit(dataset)) return fail(403, 'You cannot see what everybody said')
        const all = [...task.columns.values()]
        return new Reply(200, schema.map((column) => {
          const proposals = all.filter((c) => c.column === column.name)
          const fields = ['role_label_id', 'value_type', 'formats', 'unit', 'description'] as const
          return { column, proposals, disagreements: fields.filter((f) => new Set(proposals.map((p) => JSON.stringify(p[f]))).size > 1) }
        }))
      }
      const column = decodeURIComponent(columnRoute[2])
      if (!schema.some((c) => c.name === column)) return fail(422, `The dataset has no column '${column}'`)
      if (columnRoute[3]) {
        if (!canEdit(dataset)) return fail(403, 'You cannot change this dataset')
        const chosen = task.columns.get(`${body().annotator}/${column}`)
        if (!chosen) return fail(422, 'This person did not describe this column')
        const role = task.wire.labels.find((l) => l.id === chosen.role_label_id)?.name ?? null
        dataset.schema[column] = { value_type: chosen.value_type, formats: chosen.formats, unit: chosen.unit, description: chosen.description, role }
        return new Reply(200, schemaColumn(dataset, column, schema.find((c) => c.name === column)!.dtype, 0))
      }
      if (task.wire.status === 'closed') return fail(409, 'This task is closed')
      if (method === 'DELETE') { task.columns.delete(`${user.username}/${column}`); return new Reply(204) }
      const data = body()
      if (data.role_label_id && !task.wire.labels.some((l) => l.id === data.role_label_id)) return fail(422, 'This label does not exist')
      const description: WireColumnDescription = {
        column, annotator: user.username, annotator_username: user.username, role_label_id: data.role_label_id ?? null, value_type: data.value_type ?? 'text', formats: data.formats ?? [],
        unit: data.unit ?? null, description: data.description ?? '', updated_at: `2026-11-02T09:00:${String(task.columns.size).padStart(2, '0')}Z`,
      }
      task.columns.set(`${user.username}/${column}`, description)
      const proposal = data.proposal_id ? task.proposals.find((p) => p.id === data.proposal_id) : undefined
      if (proposal) {
        if (decidedBy(task, proposal)) return fail(409, 'You already decided on this proposal: a decision does not change')
        const said = proposal.payload.column
        const differs = [said?.role_label_id ?? null, said?.value_type ?? 'text', JSON.stringify([...(said?.formats ?? [])].sort()), said?.unit ?? null, said?.description ?? ''].map((v, i) => v !== [description.role_label_id, description.value_type, JSON.stringify([...description.formats].sort()), description.unit, description.description][i]).filter(Boolean).length
        decide(task, proposal, differs ? 'edited' : 'accepted', differs / 5, data.decision_ms ?? null)
      }
      return new Reply(200, description)
    }

    const label = rest.match(/^\/labels(?:\/([^/]+))?$/)
    if (label) {
      if (!canEdit(dataset)) return fail(403, 'You cannot change this task')
      const labels = task.wire.labels
      if (method === 'POST') {
        const data = body()
        if (labels.some((l) => l.name.toLowerCase() === String(data.name).toLowerCase())) return fail(409, 'A label with this name already exists')
        const added = labelOf(uuid(), labels.length, data as Partial<WireLabel> & { name: string })
        labels.push(added)
        return new Reply(201, added)
      }
      const found = labels.find((l) => l.id === label[1])
      if (!found) return fail(404, 'This label does not exist')
      if (method === 'PATCH') {
        const data = body()
        if (data.name && labels.some((l) => l !== found && l.name.toLowerCase() === String(data.name).toLowerCase())) return fail(409, 'A label with this name already exists')
        for (const key of ['name', 'description', 'kind', 'value_type', 'formats', 'examples'] as const) if (data[key] !== undefined && data[key] !== null) Object.assign(found, { [key]: data[key] })
        return new Reply(200, found)
      }
      // Deleting a label does not touch the answers that used it: they keep it, it is only gone from the list.
      task.wire.labels = labels.filter((l) => l !== found).map((l, position) => ({ ...l, position }))
      return new Reply(204)
    }

    if (rest === '/rows' && method === 'GET') {
      if (COLUMNAR.includes(task.wire.type)) return fail(422, 'This task describes the columns: it has no rows to answer')
      const split = pick(dataset, params.get('split'))
      const limit = Number(params.get('limit') ?? 20)
      const offset = Number(params.get('offset') ?? 0)
      const all = dataset.rows[split] ?? []
      minConfidence = params.get('min_confidence') ? Number(params.get('min_confidence')) : null
      const order = params.get('order')
      if (order) {
        if (order !== 'confidence_asc' && order !== 'confidence_desc') return fail(422, 'The order is not valid')
        const sign = order === 'confidence_asc' ? 1 : -1
        const ranked = task.proposals
          .filter((p) => p.split === split && p.status === 'active' && (!minConfidence || p.confidence === null || p.confidence >= minConfidence))
          .sort((a, b) => (a.confidence === null ? 1 : b.confidence === null ? -1 : sign * (a.confidence - b.confidence)) || a.row_index - b.row_index)
        const left = ranked.filter((p) => !task.answers.has(`${split}/${p.row_index}`) && !decidedBy(task, p)).length
        const [owner, name] = task.wire.dataset.split('/')
        const rows = ranked.slice(offset, offset + limit).map((p) => {
          const row = all[p.row_index]
          const image = IMAGES.includes(task.wire.type) ? { path: String(row[0]), url: `/api/datasets/${owner}/${name}/files/${row[0]}?version=1`, width: (row[1] as number | undefined) ?? null, height: (row[2] as number | undefined) ?? null } : null
          return { row_index: p.row_index, text: image ? '' : textOf(task, dataset, row), values: [], mine: task.answers.get(`${split}/${p.row_index}`) ?? null, proposal: proposalOf(task, split, p.row_index), image }
        })
        return new Reply(200, { split, splits: splitsOf(dataset), total: ranked.length, columns: [], rows, left })
      }
      if (IMAGES.includes(task.wire.type)) {
        if (params.get('filter') && params.get('filter') !== 'all') return fail(422, 'Only the rows of a table can be filtered and sorted')
        const [owner, name] = task.wire.dataset.split('/')
        const kind = task.wire.type.split('_')[0]
        const rows = all.slice(offset, offset + limit).map((row, i) => ({
          row_index: offset + i, text: '', values: [], mine: task.answers.get(`${split}/${offset + i}`) ?? null, proposal: proposalOf(task, split, offset + i),
          media: kind === 'audio' || kind === 'video' ? { path: String(row[0]), url: `/api/datasets/${owner}/${name}/files/${row[0]}?version=1&format=stream`, peaks_url: null, proxy_url: null, duration_s: 2.5, sample_rate: 44100, channels: 1, fps: kind === 'video' ? 25 : null, width: kind === 'video' ? 640 : null, height: kind === 'video' ? 360 : null } : null,
          series: kind === 'timeseries' ? { id: `00000000-0000-0000-0000-00000000000${i}`, key: String(row[0]), points: 2, time_column: 'time', start: '2026-01-01T00:00:00Z', end: '2026-01-01T01:00:00Z', freq: 'PT1H', value_columns: ['v'] } : null,
          image: kind !== 'image' ? null : { path: String(row[0]), url: `/api/datasets/${owner}/${name}/files/${row[0]}?version=1`, width: (row[1] as number | undefined) ?? null, height: (row[2] as number | undefined) ?? null },
        }))
        return new Reply(200, { split, splits: splitsOf(dataset), total: all.length, columns: [], rows })
      }
      if (TABULAR.includes(task.wire.type)) {
        if (limit > 200) return fail(422, 'A window has at most 200 rows')
        const filter = params.get('filter') === 'flagged' ? (task.wire.type === 'cell_review' ? 'done' : 'invalid') : (params.get('filter') ?? 'all')
        if (filter === 'invalid') return fail(422, 'Only a review of cells has flagged rows')
        const sort = params.get('sort')
        const columns = dataset.wire.columns!.map((c) => c.name)
        let picked = all.map((row, index) => ({ index, row }))
        const done = (index: number) => task.answers.get(`${split}/${index}`)?.status === 'submitted'
        if (filter === 'done') picked = picked.filter((p) => done(p.index))
        if (filter === 'todo') picked = picked.filter((p) => !done(p.index))
        if (sort) {
          const c = columns.indexOf(sort)
          if (c < 0) return fail(422, `The dataset has no column '${sort}'`)
          const sign = params.get('descending') === 'true' ? -1 : 1
          const present = picked.filter((p) => !missing(p.row[c])).sort((a, b) => {
            const [x, y] = [a.row[c], b.row[c]]
            return sign * (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).toLowerCase().localeCompare(String(y).toLowerCase()))
          })
          picked = [...present, ...picked.filter((p) => missing(p.row[c]))]
        }
        const rows = picked.slice(offset, offset + limit).map((p) => ({ row_index: p.index, text: '', values: p.row, mine: task.answers.get(`${split}/${p.index}`) ?? null, proposal: proposalOf(task, split, p.index), image: null }))
        return new Reply(200, { split, splits: splitsOf(dataset), total: picked.length, columns, rows })
      }
      if (params.get('filter') && params.get('filter') !== 'all') return fail(422, 'Only the rows of a table can be filtered and sorted')
      const rows = all.slice(offset, offset + limit).map((row, i) => ({ row_index: offset + i, text: textOf(task, dataset, row), reference: referenceOf(task, dataset, row), ...(task.wire.type === 'preference' ? preferenceOf(task, dataset, row, offset + i) : {}), values: [], mine: task.answers.get(`${split}/${offset + i}`) ?? null, proposal: proposalOf(task, split, offset + i), image: null }))
      return new Reply(200, { split, splits: splitsOf(dataset), total: all.length, columns: [], rows })
    }

    const annotation = rest.match(/^\/rows\/([^/]+)\/(\d+)\/annotation$/)
    if (annotation) {
      const key = `${decodeURIComponent(annotation[1])}/${annotation[2]}`
      if (task.wire.status === 'closed') return fail(409, 'This task is closed')
      if (method === 'DELETE') { task.answers.delete(key); return new Reply(204) }
      const data = body()
      const rowCells = (dataset.rows[decodeURIComponent(annotation[1])] ?? [])[Number(annotation[2])]
      if (!rowCells) return fail(404, 'This row does not exist')
      const text = TABULAR.includes(task.wire.type) ? '' : textOf(task, dataset, rowCells)
      const type = task.wire.type
      if (data.label_id && !task.wire.labels.some((l) => l.id === data.label_id)) return fail(422, 'This label does not exist')
      if (!['classification', 'row_label', 'preference', ...CHOOSING].includes(type) && data.label_id) return fail(422, 'This task has no single label')
      if (type !== 'regression' && !RATING.includes(type) && data.value !== undefined && data.value !== null) return fail(422, 'Only a regression or a rating is answered with a number')
      if (type === 'regression' || RATING.includes(type)) {
        const { min, max } = task.wire.config as { min: number; max: number }
        if (data.value === undefined || data.value === null) { if ((data.status ?? 'submitted') === 'submitted') return fail(422, 'A submitted answer needs a number') }
        else if (data.value < min || data.value > max) return fail(422, `The number lies within the scale: ${min} to ${max}`)
      }
      if (type !== 'ner' && data.spans) return fail(422, 'This task has no spans')
      if (type !== 'cell_review' && data.cells) return fail(422, 'Only a review of cells is answered with cells')
      if (!['qa', 'image_vqa'].includes(type) && data.pairs) return fail(422, 'This task has no questions')
      if (!CHOOSING.includes(type) && data.labels) return fail(422, 'Only an answer on an image holds several labels')
      if (!CAPTIONING.includes(type) && type !== 'text_to_text' && data.captions) return fail(422, 'Only an answer on an image holds descriptions')
      if (!GEOMETRIC.includes(type) && data.objects) return fail(422, 'Only a task of shapes is answered with shapes')
      if (type !== 'image_keypoints' && data.keypoints) return fail(422, 'Only a task of keypoints is answered with points')
      const inText = (r: { start: number; end: number }) => Number.isInteger(r.start) && Number.isInteger(r.end) && r.start >= 0 && r.end > r.start && r.end <= text.length
      const warnings: WireAnswer['warnings'] = []
      const spans: WireAnswer['spans'] = []
      const pairs: WireAnswer['pairs'] = []
      const cells: WireAnswer['cells'] = []
      const cellWarnings: WireAnswer['cell_warnings'] = []
      if (type === 'ner') {
        const given = (data.spans ?? []) as { label_id: string; start: number; end: number; value?: string | null; reason?: string | null }[]
        if (!given.length && data.status !== 'draft') return fail(422, 'An extraction needs at least one passage')
        for (const sp of given) {
          const lab = task.wire.labels.find((l) => l.id === sp.label_id)
          if (!lab) return fail(422, 'This label does not exist')
          if (!inText(sp)) return fail(422, 'A passage is outside of the text')
          if (spans.some((x) => x.label_id === sp.label_id && x.start === sp.start && x.end === sp.end)) return fail(422, 'A passage has the same label twice')
          spans.push({ label_id: sp.label_id, start: sp.start, end: sp.end, text: text.slice(sp.start, sp.end), value: sp.value ?? null, reason: sp.reason ?? null })
          if (sp.value && !matchesFormats(sp.value, lab.formats, lab.value_type)) warnings.push({ label_id: sp.label_id, start: sp.start, end: sp.end, value: sp.value, message: `The value does not follow ${lab.formats.join(' | ')}` })
        }
      }
      const choices: string[] = []
      const captions: string[] = []
      if (CHOOSING.includes(type)) {
        const multiple = Boolean((task.wire.config as { multiple?: boolean }).multiple)
        if (multiple && data.label_id) return fail(422, 'This task allows several labels: send `labels`')
        if (!multiple && data.labels) return fail(422, 'This task takes one label: send `label_id`')
        const given = [...new Set((data.labels ?? []) as string[])]
        if (given.some((id) => !task.wire.labels.some((l) => l.id === id))) return fail(422, 'This label does not exist')
        if (multiple && !given.length && (data.status ?? 'submitted') === 'submitted') return fail(422, 'A submitted answer needs at least one label')
        if (!multiple && !data.label_id && (data.status ?? 'submitted') === 'submitted') return fail(422, 'A submitted answer needs a label')
        choices.push(...given)
      }
      const regions: WireAnswer['regions'] = []
      if (REGIONAL.includes(type)) {
        const given = (data.regions ?? []) as { start: number; end: number; track?: number; label_ids?: string[]; text?: string | null; reason?: string | null }[]
        const tracks = ((task.wire.config as { tracks?: string[] }).tracks ?? ['']).length
        const limit = type.startsWith('timeseries') ? 1 : 2.5
        for (const r of given) {
          if (!(r.start >= 0 && r.end > r.start && r.end <= limit)) return fail(422, 'A region lies within the element')
          if ((r.track ?? 0) >= tracks) return fail(422, 'This track does not exist')
          if (!(r.label_ids?.length) && !(type === 'audio_transcription' && r.text)) continue
          regions.push({ start: r.start, end: r.end, track: r.track ?? 0, label_ids: r.label_ids ?? [], text: r.text ?? null, reason: r.reason ?? null })
        }
      } else if (data.regions) return fail(422, 'Only a task of regions is answered with regions')
      const tracks: WireAnswer['tracks'] = []
      if (type === 'video_tracking') {
        const given = (data.tracks ?? []) as { label_id: string; keyframes: { t: number; box: number[]; outside?: boolean }[]; reason?: string | null }[]
        for (const x of given) {
          if (!task.wire.labels.some((l) => l.id === x.label_id)) return fail(404, 'This label does not exist')
          if (new Set(x.keyframes.map((k) => k.t)).size !== x.keyframes.length) return fail(422, 'A track has one keyframe at a time')
          for (const k of x.keyframes) {
            const [x1, y1, x2, y2] = k.box
            if (!(k.t >= 0 && k.t <= 2.5)) return fail(422, 'A keyframe is within the video')
            if (!(x1 >= 0 && x1 < x2 && x2 <= 1 && y1 >= 0 && y1 < y2 && y2 <= 1)) return fail(422, 'A box has its corners in the frame')
          }
          if (!x.keyframes.some((k) => !k.outside)) return fail(422, 'A track has a keyframe where the object is seen')
          tracks.push({ label_id: x.label_id, keyframes: [...x.keyframes].sort((a, b) => a.t - b.t).map((k) => ({ t: k.t, box: k.box, outside: k.outside ?? false })), reason: x.reason ?? null })
        }
      } else if (data.tracks) return fail(422, 'Only a task of tracking is answered with tracks')
      const objects: WireAnswer['objects'] = []
      const keypoints: WireAnswer['keypoints'] = []
      const inside = (n: unknown) => typeof n === 'number' && n >= 0 && n <= 1
      if (GEOMETRIC.includes(type)) {
        const given = (data.objects ?? []) as { label_id: string; points: number[][]; reason?: string | null }[]
        const fewest = type === 'image_polyline' ? 2 : 3
        const most = Number((task.wire.config as { max_points?: number }).max_points ?? 500)
        for (const o of given) {
          if (!task.wire.labels.some((l) => l.id === o.label_id)) return fail(422, 'This label does not exist')
          if (o.points.length < fewest || o.points.length > most) return fail(422, `A shape has between ${fewest} and ${most} points`)
          if (o.points.some((p) => p.length !== 2 || !inside(p[0]) || !inside(p[1]))) return fail(422, 'The points of a shape are fractions of the image, between 0 and 1')
          objects.push({ label_id: o.label_id, points: o.points as [number, number][], reason: o.reason?.trim() || null })
        }
      }
      if (type === 'image_keypoints') {
        const given = (data.keypoints ?? []) as { instance: number; label_id: string; x: number; y: number; occluded?: boolean }[]
        const seen = new Set<string>()
        for (const k of given) {
          if (!task.wire.labels.some((l) => l.id === k.label_id)) return fail(422, 'This label does not exist')
          if (!inside(k.x) || !inside(k.y)) return fail(422, 'A point is a fraction of the image, between 0 and 1')
          if (seen.has(`${k.instance}/${k.label_id}`)) return fail(422, 'An instance has each of its points once')
          seen.add(`${k.instance}/${k.label_id}`)
          keypoints.push({ instance: k.instance, label_id: k.label_id, x: k.x, y: k.y, occluded: k.occluded ?? false })
        }
        keypoints.sort((a, b) => a.instance - b.instance || task.wire.labels.findIndex((l) => l.id === a.label_id) - task.wire.labels.findIndex((l) => l.id === b.label_id))
      }
      if (type === 'text_to_text') {
        const given = ((data.captions ?? []) as string[]).map((c) => c.trim()).filter(Boolean)
        if (!given.length && (data.status ?? 'submitted') === 'submitted') return fail(422, 'Write the text of the row')
        if (given.length > Number((task.wire.config as { max_answers?: number }).max_answers ?? 1)) return fail(422, 'This task takes fewer texts for a row')
        captions.push(...given)
      }
      if (CAPTIONING.includes(type)) {
        const given = ((data.captions ?? []) as string[]).map((c) => c.trim()).filter(Boolean)
        if (!given.length && (data.status ?? 'submitted') === 'submitted') return fail(422, 'Describe the image')
        if (given.length > 10) return fail(422, 'An image has at most 10 descriptions')
        captions.push(...given)
      }
      if (type === 'image_vqa') {
        const given = (data.pairs ?? []) as { question: string; answer?: string }[]
        if (!given.length) return fail(422, 'Ask at least one question')
        for (const p of given) {
          if (!p.question.trim()) return fail(422, 'A question cannot be empty')
          if (!(p.answer ?? '').trim()) return fail(422, 'A question needs an answer')
          pairs.push({ question: p.question.trim(), answer: (p.answer ?? '').trim(), answer_span: null, sources: [], reason: null })
        }
      }
      if (type === 'qa') {
        const given = (data.pairs ?? []) as { question: string; answer?: string; answer_span?: { start: number; end: number } | null; sources?: { start: number; end: number }[]; reason?: string | null }[]
        if (!given.length && data.status !== 'draft') return fail(422, 'A task of questions needs at least one pair')
        for (const p of given) {
          if (!p.question.trim()) return fail(422, 'A question is empty')
          if (p.answer_span && !inText(p.answer_span)) return fail(422, 'The answer is outside of the text')
          if ((p.sources ?? []).some((x) => !inText(x))) return fail(422, 'A source is outside of the text')
          const answer = p.answer_span ? text.slice(p.answer_span.start, p.answer_span.end) : (p.answer ?? '').trim()
          if (!answer) return fail(422, 'A question needs its answer')
          pairs.push({ question: p.question.trim(), answer, answer_span: p.answer_span ?? null, sources: (p.sources ?? []).map((x) => ({ ...x, text: text.slice(x.start, x.end) })), reason: p.reason ?? null })
        }
      }
      if (type === 'cell_review') {
        const given = (data.cells ?? []) as { column: string; issue_label_id: string; corrected_value?: string | null; reason?: string | null }[]
        if (!given.length && (data.status ?? 'submitted') === 'submitted') return fail(422, 'Flag at least one cell')
        const names = dataset.wire.columns!.map((c) => c.name)
        if (new Set(given.map((c) => c.column)).size !== given.length) return fail(422, 'A column is flagged once in a row')
        for (const c of [...given].sort((a, b) => names.indexOf(a.column) - names.indexOf(b.column))) {
          const position = names.indexOf(c.column)
          if (position < 0) return fail(422, `The dataset has no column '${c.column}'`)
          if (!task.wire.labels.some((l) => l.id === c.issue_label_id)) return fail(422, 'This label does not exist')
          const corrected = (c.corrected_value ?? '').trim() || null
          cells.push({ column: c.column, position, issue_label_id: c.issue_label_id, original_value: rowCells[position] === null || rowCells[position] === undefined ? null : String(rowCells[position]), corrected_value: corrected, reason: c.reason ?? null })
          const reference = schemaColumn(dataset, c.column, 'string', position)
          if (corrected && !matchesFormats(corrected, reference.formats, reference.value_type)) cellWarnings.push({ column: c.column, value: corrected, formats: reference.formats, code: 'format_mismatch' })
        }
      }
      const criteria: string[] = []
      if (type === 'preference') {
        if (!data.label_id && (data.status ?? 'submitted') === 'submitted') return fail(422, 'Say which one is better, or a tie')
        const known = (task.wire.config as { criteria?: string[] }).criteria ?? []
        for (const c of (data.criteria ?? []) as string[]) if (!known.includes(c)) return fail(422, `This criterion is not one of the task: ${c}`)
        criteria.push(...known.filter((c) => ((data.criteria ?? []) as string[]).includes(c)))
      } else if (data.criteria?.length) return fail(422, 'Only a preference has criteria')
      if (['classification', 'row_label'].includes(type) && !data.label_id && (data.status ?? 'submitted') === 'submitted') return fail(422, 'An answer needs a label')
      const answer: WireAnswer = {
        split: decodeURIComponent(annotation[1]), row_index: Number(annotation[2]), status: data.status ?? 'submitted', source: 'human', origin: 'human', proposal_id: null, label_id: data.label_id ?? null,
        reason: data.reason ?? null, value: data.value ?? null, version_number: 1, updated_at: `2026-11-02T09:00:${String(task.answers.size).padStart(2, '0')}Z`, spans, pairs, warnings, cells, cell_warnings: cellWarnings, labels: choices, captions, criteria, shown_first: type === 'preference' ? (Number(annotation[2]) % 2 ? 'B' : 'A') : null, objects, keypoints, regions, tracks,
      }
      const linked = data.proposal_id ? task.proposals.find((p) => p.id === data.proposal_id && `${p.split}/${p.row_index}` === key) : undefined
      if (data.proposal_id && !linked) return fail(404, 'This proposal does not exist')
      if (linked && decidedBy(task, linked) && answer.status === 'submitted') return fail(409, 'You already decided on this proposal: a decision does not change')
      if (linked) {
        const same = canon(linked.payload) === canon({ label_id: data.label_id, value: data.value, spans: data.spans, pairs: data.pairs, cells: data.cells, labels: data.labels, captions: data.captions, objects: data.objects, keypoints: data.keypoints, regions: data.regions, tracks: data.tracks })
        answer.origin = same ? 'model_accepted' : 'model_edited'
        answer.proposal_id = linked.id
        if (answer.status === 'submitted') decide(task, linked, same ? 'accepted' : 'edited', same ? 0 : 1, data.decision_ms ?? null)
      }
      task.answers.set(key, answer)
      return new Reply(200, answer)
    }

    if (rest === '/progress' && COLUMNAR.includes(task.wire.type)) {
      const described = [...task.columns.values()]
      const progress: WireProgress = {
        total: dataset.wire.columns!.length, mine: described.length, mine_submitted: described.length, answered_rows: new Set(described.map((c) => c.column)).size, annotators: described.length ? 1 : 0,
        by_label: task.wire.labels.map((l) => ({ label_id: l.id, answers: described.filter((c) => c.role_label_id === l.id).length })).filter((b) => b.answers > 0),
      }
      return new Reply(200, progress)
    }
    if (rest === '/progress') {
      const total = Object.values(dataset.rows).reduce((sum, r) => sum + r.length, 0)
      const mine = [...task.answers.values()]
      const progress: WireProgress = {
        total, mine: mine.length, mine_submitted: mine.filter((a) => a.status === 'submitted').length, answered_rows: mine.length, annotators: mine.length ? 1 : 0,
        by_label: task.wire.labels.map((l) => ({ label_id: l.id, answers: mine.filter((a) => a.label_id === l.id || a.spans.some((s) => s.label_id === l.id) || a.cells.some((c) => c.issue_label_id === l.id)).length })).filter((b) => b.answers > 0),
      }
      return new Reply(200, progress)
    }
    return undefined
  }
  return api
}
