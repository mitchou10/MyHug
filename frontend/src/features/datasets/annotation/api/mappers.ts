import type { ValueType } from '../format'
import type { Scale } from '../store'
import type { ApiColumnSuggestion, ApiAnswer, ApiModelStats, ApiProposal, ApiRun, ApiStats, ApiPreannotator, ApiFailedItem, AnswerOrigin, ApiColumnDescription, ApiColumnSummary, ApiLabel, ApiSchema, ApiSchemaColumn, ApiProgress, ApiRows, ApiMedia, ApiSeries, ApiTask, AnswerStatus } from './types'
import type { WireAnswer, WireProposal, WireRun, WireStats, WirePreannotator, WireFailedItem, WireColumnDescription, WireColumnSummary, WireLabel, WireProgress, WireRows, WireSchema, WireSchemaColumn, WireTask } from './wire'

export const toLabel = (wire: WireLabel): ApiLabel => ({
  id: wire.id,
  name: wire.name,
  description: wire.description,
  position: wire.position,
  kind: wire.kind as ApiLabel['kind'],
  valueType: wire.value_type as ValueType,
  formats: wire.formats,
  examples: wire.examples,
})

const scaleOf = (config: Record<string, unknown>): Scale | null =>
  typeof config.min === 'number' && typeof config.max === 'number'
    ? { min: config.min, max: config.max, step: Number(config.step ?? 1), unit: (config.unit as string | null) ?? undefined, minLabel: (config.min_label as string | null) ?? undefined, maxLabel: (config.max_label as string | null) ?? undefined }
    : null

export const toTask = (wire: WireTask): ApiTask => ({
  id: wire.id,
  dataset: wire.dataset,
  name: wire.name,
  type: wire.type as ApiTask['type'],
  status: wire.status as ApiTask['status'],
  textColumn: String((wire.config as { text_column?: unknown }).text_column ?? ''),
  scale: scaleOf(wire.config as Record<string, unknown>),
  instruction: String((wire.config as { instruction?: unknown }).instruction ?? ''),
  referenceColumn: String((wire.config as { reference_column?: unknown }).reference_column ?? ''),
  promptColumn: String((wire.config as { prompt_column?: unknown }).prompt_column ?? ''),
  outputColumns: ((wire.config as { output_columns?: unknown }).output_columns as string[] | undefined) ?? [],
  criteria: ((wire.config as { criteria?: unknown }).criteria as string[] | undefined) ?? [],
  maxAnswers: Number((wire.config as { max_answers?: unknown }).max_answers ?? 1),
  multiple: Boolean((wire.config as { multiple?: unknown }).multiple),
  maxPoints: Number((wire.config as { max_points?: unknown }).max_points ?? 500),
  tracks: ((wire.config as { tracks?: unknown }).tracks as string[] | undefined) ?? [],
  labels: wire.labels.map(toLabel).sort((a, b) => a.position - b.position),
  createdByUsername: wire.created_by_username,
  createdAt: wire.created_at,
  canEdit: wire.can_edit,
  canAnnotate: wire.can_annotate,
})

export const toAnswer = (wire: WireAnswer): ApiAnswer => ({
  split: wire.split,
  rowIndex: wire.row_index,
  status: wire.status as AnswerStatus,
  source: wire.source,
  origin: wire.origin as AnswerOrigin,
  proposalId: wire.proposal_id,
  labelId: wire.label_id,
  reason: wire.reason,
  versionNumber: wire.version_number,
  updatedAt: wire.updated_at,
  value: wire.value,
  spans: wire.spans.map((s) => ({ labelId: s.label_id, start: s.start, end: s.end, text: s.text, value: s.value, reason: s.reason })),
  pairs: wire.pairs.map((p) => ({ question: p.question, answer: p.answer, answerSpan: p.answer_span, sources: p.sources, reason: p.reason })),
  warnings: wire.warnings.map((w) => ({ labelId: w.label_id, start: w.start, end: w.end, value: w.value, message: w.message })),
  cells: wire.cells.map((c) => ({ column: c.column, position: c.position, issueLabelId: c.issue_label_id, originalValue: c.original_value, correctedValue: c.corrected_value, reason: c.reason })),
  cellWarnings: wire.cell_warnings.map((w) => ({ column: w.column, value: w.value, formats: w.formats })),
  labels: wire.labels,
  captions: wire.captions,
  criteria: wire.criteria ?? [],
  shownFirst: wire.shown_first ?? null,
  objects: wire.objects.map((o) => ({ labelId: o.label_id, points: o.points.map(([x, y]) => [x, y] as [number, number]), reason: o.reason })),
  keypoints: wire.keypoints.map((k) => ({ instance: k.instance, labelId: k.label_id, x: k.x, y: k.y, occluded: k.occluded })),
  regions: wire.regions.map((r) => ({ start: r.start, end: r.end, track: r.track, labelIds: r.label_ids, text: r.text, reason: r.reason })),
  tracks: wire.tracks.map((x) => ({ labelId: x.label_id, keyframes: x.keyframes.map((k) => ({ t: k.t, box: k.box as [number, number, number, number], outside: k.outside })), reason: x.reason })),
})

/** A proposal as an answer to start a form from: the passages have no copy of their text here, the form does not need it. */
export const toProposal = (wire: WireProposal): ApiProposal => {
  const p = wire.payload
  return {
    id: wire.id,
    runId: wire.run_id,
    confidence: wire.confidence,
    answer: {
      split: '', rowIndex: -1, status: 'draft', source: 'model', origin: 'human', proposalId: wire.id, versionNumber: 0, updatedAt: '',
      labelId: p.label_id ?? null,
      reason: p.reason ?? null,
      value: p.value ?? null,
      spans: (p.spans ?? []).map((s) => ({ labelId: s.label_id, start: s.start, end: s.end, text: '', value: s.value ?? null, reason: s.reason ?? null })),
      pairs: (p.pairs ?? []).map((q) => ({ question: q.question, answer: q.answer ?? '', answerSpan: q.answer_span ?? null, sources: (q.sources ?? []).map((r) => ({ ...r, text: '' })), reason: q.reason ?? null })),
      warnings: [],
      cells: (p.cells ?? []).map((c, i) => ({ column: c.column, position: i, issueLabelId: c.issue_label_id, originalValue: null, correctedValue: c.corrected_value ?? null, reason: c.reason ?? null })),
      cellWarnings: [],
      labels: p.labels ?? [],
      captions: p.captions ?? [],
      criteria: [],
      shownFirst: null,
      objects: (p.objects ?? []).map((o) => ({ labelId: o.label_id, points: o.points.map(([x, y]) => [x, y] as [number, number]), reason: o.reason ?? null })),
      keypoints: (p.keypoints ?? []).map((k) => ({ instance: k.instance, labelId: k.label_id, x: k.x, y: k.y, occluded: k.occluded ?? false })),
      regions: (p.regions ?? []).map((r) => ({ start: r.start, end: r.end, track: r.track ?? 0, labelIds: r.label_ids ?? [], text: r.text ?? null, reason: r.reason ?? null })),
      tracks: (p.tracks ?? []).map((x) => ({ labelId: x.label_id, keyframes: x.keyframes.map((k) => ({ t: k.t, box: k.box as [number, number, number, number], outside: k.outside ?? false })), reason: x.reason ?? null })),
    },
  }
}

export const toRun = (r: WireRun): ApiRun => ({
  id: r.id, taskId: r.task_id, status: r.status, model: r.model, version: r.version, expected: r.expected, startedByUsername: r.started_by_username, createdAt: r.created_at,
  proposals: r.proposals, active: r.active, accepted: r.accepted, edited: r.edited, rejected: r.rejected, canEdit: r.can_edit,
  updatedAt: r.updated_at, preannotator: r.preannotator ?? null, error: r.error ?? null, queue: r.queue ?? null, preannotatorOnline: r.preannotator_online ?? null,
  params: r.params, selection: r.selection ?? {},
})

export const toPreannotator = (p: WirePreannotator): ApiPreannotator => ({
  owner: p.owner, name: p.name, version: p.version, description: p.description, taskTypes: p.task_types, modalities: p.modalities, languages: p.languages, maxBatch: p.max_batch,
  params: p.params.map((x) => ({ name: x.name, type: x.type as ApiPreannotator['params'][number]['type'], default: x.default, min: x.min, max: x.max, choices: x.choices, description: x.description })),
  shared: p.shared, online: p.online, left: p.left, lastSeenAt: p.last_seen_at,
})
export const toFailedItem = (f: WireFailedItem): ApiFailedItem => ({ split: f.split, rowIndex: f.row_index, tries: f.tries, message: f.message })

const toModelStats = (m: WireStats['models'][number]): ApiModelStats => ({
  model: m.model, version: m.version, decided: m.decided, accepted: m.accepted, edited: m.edited, rejected: m.rejected, acceptRate: m.accept_rate, editRate: m.edit_rate, rejectRate: m.reject_rate,
  score: m.score, meanEditScore: m.mean_edit_score, meanDecisionMs: m.mean_decision_ms,
  bands: (m.bands ?? []).map((b) => ({ low: b.low, high: b.high, decided: b.decided, accepted: b.accepted, edited: b.edited, rejected: b.rejected, acceptRate: b.accept_rate })),
})
export const toStats = (wire: WireStats): ApiStats => ({ models: wire.models.map(toModelStats), mineOnly: wire.mine_only })

const toMedia = (w: NonNullable<WireRows['rows'][number]['media']>): ApiMedia => ({
  path: w.path, url: w.url, peaksUrl: w.peaks_url, proxyUrl: w.proxy_url, durationS: w.duration_s,
  sampleRate: w.sample_rate, channels: w.channels, fps: w.fps, width: w.width, height: w.height,
})
const toSeries = (w: NonNullable<WireRows['rows'][number]['series']>): ApiSeries => ({
  id: w.id, key: w.key, points: w.points, timeColumn: w.time_column, start: w.start, end: w.end, freq: w.freq, valueColumns: w.value_columns as string[],
})

export const toRows = (wire: WireRows): ApiRows => ({
  split: wire.split,
  splits: wire.splits,
  total: wire.total,
  left: wire.left ?? null,
  columns: wire.columns,
  rows: wire.rows.map((r) => ({ rowIndex: r.row_index, text: r.text, reference: r.reference ?? null, outputs: r.outputs ?? null, shownFirst: r.shown_first ?? null, values: r.values, mine: r.mine && toAnswer(r.mine), proposal: r.proposal && toProposal(r.proposal), image: r.image, media: r.media ? toMedia(r.media) : null, series: r.series ? toSeries(r.series) : null })),
})

export const toProgress = (wire: WireProgress): ApiProgress => ({
  total: wire.total,
  mine: wire.mine,
  mineSubmitted: wire.mine_submitted,
  answeredRows: wire.answered_rows,
  annotators: wire.annotators,
  byLabel: wire.by_label.map((b) => ({ labelId: b.label_id, answers: b.answers })),
})

export const toSchemaColumn = (c: WireSchemaColumn): ApiSchemaColumn => ({
  id: c.id, position: c.position, name: c.name, dtype: c.dtype, valueType: c.value_type as ValueType, formats: c.formats, unit: c.unit, description: c.description, role: c.role, isRowKey: c.is_row_key,
})

export const toSchema = (wire: WireSchema): ApiSchema => ({ version: wire.version, columns: wire.columns.map(toSchemaColumn), nullTokens: wire.null_tokens, canEdit: wire.can_edit })

export const toColumnDescription = (c: WireColumnDescription): ApiColumnDescription => ({
  column: c.column, annotator: c.annotator, annotatorUsername: c.annotator_username, roleLabelId: c.role_label_id, valueType: c.value_type as ValueType, formats: c.formats, unit: c.unit, description: c.description, updatedAt: c.updated_at,
})

/** A proposal for a column, as the form of the column starts from it. */
export const toColumnSuggestion = (wire: WireProposal): ApiColumnSuggestion => {
  const c = wire.payload.column
  return { id: wire.id, runId: wire.run_id, confidence: wire.confidence, column: c?.name ?? '', roleLabelId: c?.role_label_id ?? null, valueType: (c?.value_type ?? 'text') as ApiColumnSuggestion['valueType'], formats: c?.formats ?? [], unit: c?.unit ?? null, description: c?.description ?? '' }
}
export const toColumnSummary = (s: WireColumnSummary): ApiColumnSummary => ({ column: toSchemaColumn(s.column), proposals: s.proposals.map(toColumnDescription), disagreements: s.disagreements })
