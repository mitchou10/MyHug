import type { ApiAnswer, ApiProgress, ApiRows, ApiTask, AnswerStatus } from './types'
import type { WireAnswer, WireProgress, WireRows, WireTask } from './wire'

export const toTask = (wire: WireTask): ApiTask => ({
  id: wire.id,
  dataset: wire.dataset,
  name: wire.name,
  type: wire.type as ApiTask['type'],
  status: wire.status as ApiTask['status'],
  textColumn: String((wire.config as { text_column?: unknown }).text_column ?? ''),
  labels: [...wire.labels].sort((a, b) => a.position - b.position),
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
})

export const toRows = (wire: WireRows): ApiRows => ({
  split: wire.split,
  splits: wire.splits,
  total: wire.total,
  rows: wire.rows.map((r) => ({ rowIndex: r.row_index, text: r.text, mine: r.mine && toAnswer(r.mine) })),
})

export const toProgress = (wire: WireProgress): ApiProgress => ({
  total: wire.total,
  mine: wire.mine,
  mineSubmitted: wire.mine_submitted,
  answeredRows: wire.answered_rows,
  annotators: wire.annotators,
  byLabel: wire.by_label.map((b) => ({ labelId: b.label_id, answers: b.answers })),
})
