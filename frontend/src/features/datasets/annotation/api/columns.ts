import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { ValueType } from '../format'
import { toColumnDescription, toColumnSuggestion, toColumnSummary, toSchema, toSchemaColumn } from './mappers'
import { keys } from './tasks'
import type { ApiColumnDescription, ApiColumnSuggestion, ApiColumnSummary, ApiSchema, ApiSchemaColumn } from './types'
import type { WireProposal, WireColumnDescription, WireColumnSummary, WireSchema, WireSchemaColumn } from './wire'

const schemaOf = (dataset: string) => `/api/datasets/${dataset.split('/').map(encodeURIComponent).join('/')}/schema`
const columnsOf = (taskId: string) => `/api/tasks/${encodeURIComponent(taskId)}/columns`
const columnAddress = (taskId: string, column: string) => `${columnsOf(taskId)}/${encodeURIComponent(column)}`

const columnKeys = {
  schema: (dataset: string) => ['schema', dataset] as const,
  mine: (taskId: string) => ['tasks', 'columns', taskId] as const,
  summary: (taskId: string) => ['tasks', 'columns-summary', taskId] as const,
  suggestions: (taskId: string) => ['tasks', 'columns-suggestions', taskId] as const,
}

/** What each column of the dataset is and should hold: the schema of reference of its latest version. */
export function useSchema(dataset: string, enabled = true) {
  return useQuery({ queryKey: columnKeys.schema(dataset), queryFn: async (): Promise<ApiSchema> => toSchema(await api<WireSchema>(schemaOf(dataset))), enabled })
}

/** My descriptions of the columns. */
export function useMyColumns(taskId: string) {
  return useQuery({ queryKey: columnKeys.mine(taskId), queryFn: async (): Promise<ApiColumnDescription[]> => (await api<WireColumnDescription[]>(columnsOf(taskId))).map(toColumnDescription) })
}

/** What models proposed for the columns, that I have not decided on yet. */
export function useColumnSuggestions(taskId: string, enabled: boolean) {
  return useQuery({ queryKey: columnKeys.suggestions(taskId), queryFn: async (): Promise<ApiColumnSuggestion[]> => (await api<WireProposal[]>(`${columnsOf(taskId)}/proposals`)).map(toColumnSuggestion), enabled })
}

/** What everybody said of each column (for the people who can edit the dataset). */
export function useColumnSummary(taskId: string, enabled: boolean) {
  return useQuery({ queryKey: columnKeys.summary(taskId), queryFn: async (): Promise<ApiColumnSummary[]> => (await api<WireColumnSummary[]>(`${columnsOf(taskId)}/summary`)).map(toColumnSummary), enabled })
}

/** `proposalId`: this description is about that proposal of a model (the server says whether it was kept or corrected). */
export interface ColumnWrite { roleLabelId: string | null; valueType: ValueType; formats: string[]; unit: string | null; description: string; proposalId?: string; decisionMs?: number }

/** What changes when a description is made, changed or taken back: mine, the summary, and my progress. */
function useRefreshColumns(taskId: string) {
  const client = useQueryClient()
  return () => Promise.all([
    client.invalidateQueries({ queryKey: columnKeys.mine(taskId) }),
    client.invalidateQueries({ queryKey: columnKeys.summary(taskId) }),
    client.invalidateQueries({ queryKey: columnKeys.suggestions(taskId) }),
    client.invalidateQueries({ queryKey: keys.progress(taskId) }),
  ])
}

export function usePutColumn(taskId: string) {
  const refresh = useRefreshColumns(taskId)
  return useMutation({
    mutationFn: async ({ column, ...body }: { column: string } & ColumnWrite): Promise<ApiColumnDescription> =>
      toColumnDescription(await api<WireColumnDescription>(columnAddress(taskId, column), { method: 'PUT', json: { role_label_id: body.roleLabelId, value_type: body.valueType, formats: body.formats, unit: body.unit, description: body.description, ...(body.proposalId ? { proposal_id: body.proposalId, decision_ms: body.decisionMs === undefined ? undefined : Math.round(body.decisionMs) } : {}) } })),
    onSuccess: refresh,
  })
}

/** Rejects a proposal for a column: it is not shown to me again, and it counts against the model. */
export function useRejectSuggestion(taskId: string) {
  const refresh = useRefreshColumns(taskId)
  return useMutation({
    mutationFn: ({ id, decisionMs }: { id: string; decisionMs?: number }) => api<{ proposal_id: string }>(`/api/proposals/${encodeURIComponent(id)}/reject`, { method: 'POST', json: decisionMs === undefined ? {} : { decision_ms: Math.round(decisionMs) } }),
    onSuccess: refresh,
  })
}

export function useDeleteColumn(taskId: string) {
  const refresh = useRefreshColumns(taskId)
  return useMutation({ mutationFn: (column: string) => api<void>(columnAddress(taskId, column), { method: 'DELETE' }), onSuccess: refresh })
}

/** Takes the proposal of one person as the schema of the column: the schema of the dataset changes. */
export function useApplyColumn(taskId: string, dataset: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({ column, annotator }: { column: string; annotator: string }): Promise<ApiSchemaColumn> =>
      toSchemaColumn(await api<WireSchemaColumn>(`${columnAddress(taskId, column)}/apply`, { method: 'POST', json: { annotator } })),
    onSuccess: () => Promise.all([client.invalidateQueries({ queryKey: columnKeys.schema(dataset) }), client.invalidateQueries({ queryKey: columnKeys.summary(taskId) })]),
  })
}
