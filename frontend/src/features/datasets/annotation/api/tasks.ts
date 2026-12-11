import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { ValueType } from '../format'
import type { Scale } from '../store'
import { toAnswer, toProgress, toRows, toTask } from './mappers'
import type { ApiAnswer, ApiKeypoint, ApiLabel, ApiProgress, ApiRange, ApiRegion, ApiRows, ApiShape, ApiTask, ApiTaskType, ApiTrack } from './types'
import type { WireAnswer, WireProgress, WireRows, WireTask } from './wire'

export const keys = {
  all: ['tasks'] as const,
  ofDataset: (dataset: string) => ['tasks', 'dataset', dataset] as const,
  one: (id: string) => ['tasks', 'one', id] as const,
  rows: (id: string, split: string | null, offset: number) => ['tasks', 'rows', id, split, offset] as const,
  rowsOf: (id: string) => ['tasks', 'rows', id] as const,
  progress: (id: string) => ['tasks', 'progress', id] as const,
}

const tasksOf = (dataset: string) => `/api/datasets/${dataset.split('/').map(encodeURIComponent).join('/')}/tasks`
const one = (id: string) => `/api/tasks/${encodeURIComponent(id)}`

/** The tasks of annotation of a dataset: only the ones the person can see. */
export function useTasks(dataset: string, enabled = true) {
  return useQuery({
    queryKey: keys.ofDataset(dataset),
    queryFn: async (): Promise<ApiTask[]> => (await api<WireTask[]>(tasksOf(dataset))).map(toTask),
    enabled,
  })
}

/** One task with its labels. A 404 says the task does not exist (or is not for this person). */
export function useTask(id: string | undefined, enabled = true) {
  return useQuery({
    queryKey: keys.one(id ?? ''),
    queryFn: async (): Promise<ApiTask> => toTask(await api<WireTask>(one(id!))),
    enabled: !!id && enabled,
    retry: false,
  })
}

/** How a change to a task shows everywhere: the task, and the list of the dataset it belongs to. */
function useRefresh() {
  const client = useQueryClient()
  return (task: ApiTask) => {
    client.setQueryData(keys.one(task.id), task)
    return client.invalidateQueries({ queryKey: keys.ofDataset(task.dataset) })
  }
}

/** What a person writes of a label. The kind, the type of value, the formats and the examples are for the extraction of entities only. */
export interface LabelWrite { name: string; description: string; kind?: 'entity' | 'semantic'; valueType?: ValueType; formats?: string[]; examples?: string[] }

/** The label as the server takes it (snake_case), with what only an extraction has when the task is one. */
const labelBody = (type: ApiTaskType, l: LabelWrite) => ({
  name: l.name,
  description: l.description,
  ...(type === 'ner' ? { kind: l.kind ?? 'entity', value_type: l.valueType ?? 'text', formats: l.formats ?? [], examples: l.examples ?? [] } : {}),
})

/** The scale as the server takes it (snake_case). */
const scaleBody = (s: Scale) => ({ min: s.min, max: s.max, step: s.step, unit: s.unit ?? null, min_label: s.minLabel ?? null, max_label: s.maxLabel ?? null })

export interface NewTask { name: string; type: ApiTaskType; textColumn?: string; labels: LabelWrite[]; scale?: Scale; multiple?: boolean; maxPoints?: number; tracks?: string[]; referenceColumn?: string; instruction?: string; maxAnswers?: number; promptColumn?: string; outputColumns?: string[]; criteria?: string[] }

export function useCreateTask(dataset: string) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (input: NewTask): Promise<ApiTask> =>
      toTask(await api<WireTask>(tasksOf(dataset), { method: 'POST', json: { name: input.name, type: input.type, ...(input.textColumn ? { text_column: input.textColumn } : {}), labels: input.labels.map((l) => labelBody(input.type, l)), ...(input.scale ? { scale: scaleBody(input.scale) } : {}), ...(input.multiple ? { multiple: true } : {}), ...(input.maxPoints ? { max_points: input.maxPoints } : {}), ...(input.tracks?.length ? { tracks: input.tracks } : {}), ...(input.referenceColumn ? { reference_column: input.referenceColumn } : {}), ...(input.instruction ? { instruction: input.instruction } : {}), ...(input.maxAnswers && input.maxAnswers > 1 ? { max_answers: input.maxAnswers } : {}), ...(input.promptColumn ? { prompt_column: input.promptColumn } : {}), ...(input.outputColumns ? { output_columns: input.outputColumns } : {}), ...(input.criteria?.length ? { criteria: input.criteria } : {}) } })),
    onSuccess: refresh,
  })
}

export function useUpdateTask(task: ApiTask) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async ({ scale, ...patch }: { name?: string; status?: 'open' | 'closed'; scale?: Scale; instruction?: string }): Promise<ApiTask> => toTask(await api<WireTask>(one(task.id), { method: 'PATCH', json: { ...patch, ...(scale ? { scale: scaleBody(scale) } : {}) } })),
    onSuccess: refresh,
  })
}

export function useDeleteTask(task: ApiTask) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>(one(task.id), { method: 'DELETE' }),
    onSuccess: () => {
      client.removeQueries({ queryKey: keys.one(task.id) })
      return client.invalidateQueries({ queryKey: keys.ofDataset(task.dataset) })
    },
  })
}

// ---- the labels: each change gives back the whole task, so the screens never guess an id

export function useDeleteLabel(task: ApiTask) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (id: string) => {
      await api(`${one(task.id)}/labels/${encodeURIComponent(id)}`, { method: 'DELETE' })
      return toTask(await api<WireTask>(one(task.id)))
    },
    onSuccess: refresh,
  })
}

// ---- the rows to annotate and my answers

export const ROWS_PER_PAGE = 20

/** What a table is asked for besides its window: the rows I answered or not yet, and a column to sort by. */
export type ReviewOrder = 'confidence_asc' | 'confidence_desc'
/** How the rows are asked for. `minConfidence` hides the proposals less sure than that; `order` makes a review of the rows that have one. */
export interface TableView { filter: 'all' | 'todo' | 'done' | 'flagged'; sort: string | null; descending: boolean; minConfidence?: number | null; order?: ReviewOrder | null }
export const plainView: TableView = { filter: 'all', sort: null, descending: false }

/** A page of the rows of a task, each with my answer. `split` empty: the one the server picks. */
export function useTaskRows(id: string, split: string | null, offset: number, view: TableView = plainView, limit = ROWS_PER_PAGE) {
  return useQuery({
    queryKey: [...keys.rows(id, split, offset), view, limit],
    queryFn: async (): Promise<ApiRows> => {
      const params = new URLSearchParams({ offset: String(offset), limit: String(limit) })
      if (split) params.set('split', split)
      if (view.filter !== 'all') params.set('filter', view.filter)
      if (view.sort) { params.set('sort', view.sort); if (view.descending) params.set('descending', 'true') }
      if (view.minConfidence) params.set('min_confidence', String(view.minConfidence))
      if (view.order) params.set('order', view.order)
      return toRows(await api<WireRows>(`${one(id)}/rows?${params}`))
    },
    placeholderData: (previous) => previous,
  })
}

export function useProgress(id: string) {
  return useQuery({
    queryKey: keys.progress(id),
    queryFn: async (): Promise<ApiProgress> => toProgress(await api<WireProgress>(`${one(id)}/progress`)),
  })
}

const answerAddress = (id: string, split: string, rowIndex: number) => `${one(id)}/rows/${encodeURIComponent(split)}/${rowIndex}/annotation`

/** What I say about a row: a label (classification), the passages (extraction) or the pairs (questions), in characters. Only what is given is sent. */
export interface SpanDraft extends ApiRange { labelId: string; value: string | null; reason: string | null }
export interface PairDraft { question: string; answer: string; answerSpan: ApiRange | null; sources: ApiRange[]; reason: string | null }
/** A cell flagged in a row, found by the name of its column. */
export interface CellDraft { column: string; issueLabelId: string; correctedValue: string | null; reason: string | null }
export interface AnswerInput {
  split: string
  rowIndex: number
  labelId?: string | null
  reason?: string | null
  /** A regression: the number, or null for none. */
  value?: number | null
  spans?: SpanDraft[]
  pairs?: PairDraft[]
  cells?: CellDraft[]
  /** An image that may have several labels, and its descriptions. */
  labels?: string[]
  captions?: string[]
  /** A preference: the criteria that made the choice. */
  criteria?: string[]
  /** An image: the shapes drawn on it, or the points of its instances. */
  objects?: ApiShape[]
  keypoints?: ApiKeypoint[]
  /** A sound, a video or a series: its stretches. */
  regions?: ApiRegion[]
  /** A video: the objects followed through it. */
  tracks?: ApiTrack[]
  status?: 'draft' | 'submitted'
  /** The proposal of a model this answer is about: the server says whether it was kept or corrected, and records it. */
  proposalId?: string | null
  decisionMs?: number
}

const answerBody = ({ labelId, reason, value, spans, pairs, cells, labels, captions, criteria, objects, keypoints, regions, tracks, status = 'submitted', proposalId, decisionMs }: AnswerInput) => ({
  status,
  ...(proposalId ? { proposal_id: proposalId } : {}),
  ...(decisionMs !== undefined ? { decision_ms: Math.round(decisionMs) } : {}),
  ...(value !== undefined ? { value } : {}),
  ...(labelId !== undefined ? { label_id: labelId } : {}),
  ...(labels ? { labels } : {}),
  ...(captions ? { captions } : {}),
  ...(criteria ? { criteria } : {}),
  ...(objects ? { objects: objects.map((o) => ({ label_id: o.labelId, points: o.points, reason: o.reason })) } : {}),
  ...(keypoints ? { keypoints: keypoints.map((k) => ({ instance: k.instance, label_id: k.labelId, x: k.x, y: k.y, occluded: k.occluded })) } : {}),
  ...(regions ? { regions: regions.map((r) => ({ start: r.start, end: r.end, track: r.track, label_ids: r.labelIds, text: r.text, reason: r.reason })) } : {}),
  ...(tracks ? { tracks: tracks.map((x) => ({ label_id: x.labelId, keyframes: x.keyframes, reason: x.reason })) } : {}),
  ...(reason !== undefined ? { reason } : {}),
  ...(spans ? { spans: spans.map((s) => ({ label_id: s.labelId, start: s.start, end: s.end, value: s.value, reason: s.reason })) } : {}),
  ...(cells ? { cells: cells.map((c) => ({ column: c.column, issue_label_id: c.issueLabelId, corrected_value: c.correctedValue, reason: c.reason })) } : {}),
  ...(pairs ? { pairs: pairs.map((p) => ({ question: p.question, answer: p.answer, answer_span: p.answerSpan, sources: p.sources.map(({ start, end }) => ({ start, end })), reason: p.reason })) } : {}),
})

/** Saves my answer to a row (it replaces the one before). The rows and the progress are read again. */
export function usePutAnswer(taskId: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (input: AnswerInput): Promise<ApiAnswer> =>
      toAnswer(await api<WireAnswer>(answerAddress(taskId, input.split, input.rowIndex), { method: 'PUT', json: answerBody(input) })),
    onSuccess: () => Promise.all([client.invalidateQueries({ queryKey: keys.rowsOf(taskId) }), client.invalidateQueries({ queryKey: keys.progress(taskId) })]),
  })
}

export function useDeleteAnswer(taskId: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ split, rowIndex }: { split: string; rowIndex: number }) => api<void>(answerAddress(taskId, split, rowIndex), { method: 'DELETE' }),
    onSuccess: () => Promise.all([client.invalidateQueries({ queryKey: keys.rowsOf(taskId) }), client.invalidateQueries({ queryKey: keys.progress(taskId) })]),
  })
}

export interface TaskEdit { name: string; status: 'open' | 'closed'; scale?: Scale; instruction?: string; labels: ({ id: string } & LabelWrite)[] }

const same = (a: string[], b: string[]) => a.length === b.length && a.every((x, i) => x === b[i])
const unchanged = (old: ApiLabel, l: LabelWrite) =>
  old.name === l.name && old.description === l.description && (l.kind ?? old.kind) === old.kind && (l.valueType ?? old.valueType) === old.valueType && same(l.formats ?? old.formats, old.formats) && same(l.examples ?? old.examples, old.examples)

/**
 * Saves what the editor changed in one go: the name and status of the task, then its labels (the ones taken out, the ones
 * renamed or described again, the new ones, whose id the server has not given yet). Gives back the task as it now is.
 */
export function useSaveTask(task: ApiTask) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (edit: TaskEdit): Promise<ApiTask> => {
      const scaleChanged = !!edit.scale && JSON.stringify(scaleBody(edit.scale)) !== JSON.stringify(task.scale && scaleBody(task.scale))
      const askChanged = edit.instruction !== undefined && edit.instruction !== task.instruction
      if (edit.name !== task.name || edit.status !== task.status || scaleChanged || askChanged) await api(one(task.id), { method: 'PATCH', json: { name: edit.name, status: edit.status, ...(scaleChanged ? { scale: scaleBody(edit.scale!) } : {}), ...(askChanged ? { instruction: edit.instruction } : {}) } })
      const known = new Map(task.labels.map((l) => [l.id, l]))
      for (const old of task.labels) if (!edit.labels.some((l) => l.id === old.id)) await api(`${one(task.id)}/labels/${encodeURIComponent(old.id)}`, { method: 'DELETE' })
      for (const label of edit.labels) {
        const old = known.get(label.id)
        if (!old) await api(`${one(task.id)}/labels`, { method: 'POST', json: labelBody(task.type, label) })
        else if (!unchanged(old, label)) await api(`${one(task.id)}/labels/${encodeURIComponent(label.id)}`, { method: 'PATCH', json: labelBody(task.type, label) })
      }
      return toTask(await api<WireTask>(one(task.id)))
    },
    onSuccess: refresh,
  })
}
