import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { toAnswer, toProgress, toRows, toTask } from './mappers'
import type { ApiAnswer, ApiProgress, ApiRows, ApiTask } from './types'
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

export interface NewTask { name: string; textColumn: string; labels: { name: string; description: string }[] }

export function useCreateTask(dataset: string) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (input: NewTask): Promise<ApiTask> =>
      toTask(await api<WireTask>(tasksOf(dataset), { method: 'POST', json: { name: input.name, type: 'classification', text_column: input.textColumn, labels: input.labels } })),
    onSuccess: refresh,
  })
}

export function useUpdateTask(task: ApiTask) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (patch: { name?: string; status?: 'open' | 'closed' }): Promise<ApiTask> => toTask(await api<WireTask>(one(task.id), { method: 'PATCH', json: patch })),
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

export function useAddLabel(task: ApiTask) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (label: { name: string; description: string }) => {
      await api(`${one(task.id)}/labels`, { method: 'POST', json: label })
      return toTask(await api<WireTask>(one(task.id)))
    },
    onSuccess: refresh,
  })
}

export function useUpdateLabel(task: ApiTask) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async ({ id, ...patch }: { id: string; name?: string; description?: string }) => {
      await api(`${one(task.id)}/labels/${encodeURIComponent(id)}`, { method: 'PATCH', json: patch })
      return toTask(await api<WireTask>(one(task.id)))
    },
    onSuccess: refresh,
  })
}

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

/** A page of the rows of a task, each with my answer. `split` empty: the one the server picks. */
export function useTaskRows(id: string, split: string | null, offset: number) {
  return useQuery({
    queryKey: keys.rows(id, split, offset),
    queryFn: async (): Promise<ApiRows> => {
      const params = new URLSearchParams({ offset: String(offset), limit: String(ROWS_PER_PAGE) })
      if (split) params.set('split', split)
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

export interface AnswerInput { split: string; rowIndex: number; labelId: string | null; reason: string | null; status?: 'draft' | 'submitted' }

/** Saves my answer to a row (it replaces the one before). The rows and the progress are read again. */
export function usePutAnswer(taskId: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({ split, rowIndex, labelId, reason, status = 'submitted' }: AnswerInput): Promise<ApiAnswer> =>
      toAnswer(await api<WireAnswer>(answerAddress(taskId, split, rowIndex), { method: 'PUT', json: { label_id: labelId, reason, status } })),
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

export interface TaskEdit { name: string; status: 'open' | 'closed'; labels: { id: string; name: string; description: string }[] }

/**
 * Saves what the editor changed in one go: the name and status of the task, then its labels (the ones taken out, the ones
 * renamed or described again, the new ones, whose id the server has not given yet). Gives back the task as it now is.
 */
export function useSaveTask(task: ApiTask) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (edit: TaskEdit): Promise<ApiTask> => {
      if (edit.name !== task.name || edit.status !== task.status) await api(one(task.id), { method: 'PATCH', json: { name: edit.name, status: edit.status } })
      const known = new Map(task.labels.map((l) => [l.id, l]))
      for (const old of task.labels) if (!edit.labels.some((l) => l.id === old.id)) await api(`${one(task.id)}/labels/${encodeURIComponent(old.id)}`, { method: 'DELETE' })
      for (const label of edit.labels) {
        const old = known.get(label.id)
        if (!old) await api(`${one(task.id)}/labels`, { method: 'POST', json: { name: label.name, description: label.description } })
        else if (old.name !== label.name || old.description !== label.description) await api(`${one(task.id)}/labels/${encodeURIComponent(label.id)}`, { method: 'PATCH', json: { name: label.name, description: label.description } })
      }
      return toTask(await api<WireTask>(one(task.id)))
    },
    onSuccess: refresh,
  })
}
