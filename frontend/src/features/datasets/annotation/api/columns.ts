import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { ValueType } from '../format'
import { toColumnDescription, toColumnSummary, toSchema, toSchemaColumn } from './mappers'
import { keys } from './tasks'
import type { ApiColumnDescription, ApiColumnSummary, ApiSchema, ApiSchemaColumn } from './types'
import type { WireColumnDescription, WireColumnSummary, WireSchema, WireSchemaColumn } from './wire'

const schemaOf = (dataset: string) => `/api/datasets/${dataset.split('/').map(encodeURIComponent).join('/')}/schema`
const columnsOf = (taskId: string) => `/api/tasks/${encodeURIComponent(taskId)}/columns`
const columnAddress = (taskId: string, column: string) => `${columnsOf(taskId)}/${encodeURIComponent(column)}`

const columnKeys = {
  schema: (dataset: string) => ['schema', dataset] as const,
  mine: (taskId: string) => ['tasks', 'columns', taskId] as const,
  summary: (taskId: string) => ['tasks', 'columns-summary', taskId] as const,
}

/** What each column of the dataset is and should hold: the schema of reference of its latest version. */
export function useSchema(dataset: string, enabled = true) {
  return useQuery({ queryKey: columnKeys.schema(dataset), queryFn: async (): Promise<ApiSchema> => toSchema(await api<WireSchema>(schemaOf(dataset))), enabled })
}

/** My descriptions of the columns. */
export function useMyColumns(taskId: string) {
  return useQuery({ queryKey: columnKeys.mine(taskId), queryFn: async (): Promise<ApiColumnDescription[]> => (await api<WireColumnDescription[]>(columnsOf(taskId))).map(toColumnDescription) })
}

/** What everybody said of each column (for the people who can edit the dataset). */
export function useColumnSummary(taskId: string, enabled: boolean) {
  return useQuery({ queryKey: columnKeys.summary(taskId), queryFn: async (): Promise<ApiColumnSummary[]> => (await api<WireColumnSummary[]>(`${columnsOf(taskId)}/summary`)).map(toColumnSummary), enabled })
}

export interface ColumnWrite { roleLabelId: string | null; valueType: ValueType; formats: string[]; unit: string | null; description: string }

/** What changes when a description is made, changed or taken back: mine, the summary, and my progress. */
function useRefreshColumns(taskId: string) {
  const client = useQueryClient()
  return () => Promise.all([
    client.invalidateQueries({ queryKey: columnKeys.mine(taskId) }),
    client.invalidateQueries({ queryKey: columnKeys.summary(taskId) }),
    client.invalidateQueries({ queryKey: keys.progress(taskId) }),
  ])
}

export function usePutColumn(taskId: string) {
  const refresh = useRefreshColumns(taskId)
  return useMutation({
    mutationFn: async ({ column, ...body }: { column: string } & ColumnWrite): Promise<ApiColumnDescription> =>
      toColumnDescription(await api<WireColumnDescription>(columnAddress(taskId, column), { method: 'PUT', json: { role_label_id: body.roleLabelId, value_type: body.valueType, formats: body.formats, unit: body.unit, description: body.description } })),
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
