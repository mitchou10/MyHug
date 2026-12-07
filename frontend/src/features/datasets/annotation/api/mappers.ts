import type { ValueType } from '../format'
import type { Scale } from '../store'
import type { ApiAnswer, ApiColumnDescription, ApiColumnSummary, ApiLabel, ApiSchema, ApiSchemaColumn, ApiProgress, ApiRows, ApiTask, AnswerStatus } from './types'
import type { WireAnswer, WireColumnDescription, WireColumnSummary, WireLabel, WireProgress, WireRows, WireSchema, WireSchemaColumn, WireTask } from './wire'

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
})

export const toRows = (wire: WireRows): ApiRows => ({
  split: wire.split,
  splits: wire.splits,
  total: wire.total,
  columns: wire.columns,
  rows: wire.rows.map((r) => ({ rowIndex: r.row_index, text: r.text, values: r.values, mine: r.mine && toAnswer(r.mine) })),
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

export const toColumnSummary = (s: WireColumnSummary): ApiColumnSummary => ({ column: toSchemaColumn(s.column), proposals: s.proposals.map(toColumnDescription), disagreements: s.disagreements })
