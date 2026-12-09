import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { toAnswer, toFailedItem, toPreannotator, toRun, toStats } from './mappers'
import { keys } from './tasks'
import type { ApiAnswer, ApiFailedItem, ApiPreannotator, ApiRun, ApiStats } from './types'
import type { WireAnswer, WireFailedItem, WirePreannotator, WireRun, WireStats } from './wire'

const runsKey = (taskId: string) => ['preannotations', 'runs', taskId] as const
const statsKey = (taskId: string) => ['preannotations', 'stats', taskId] as const
const task = (id: string) => `/api/tasks/${encodeURIComponent(id)}`

/** The runs of a task, the latest first. Only the people who can annotate it may read them. */
export function useRuns(taskId: string, enabled = true) {
  return useQuery({
    queryKey: runsKey(taskId),
    queryFn: async (): Promise<ApiRun[]> => (await api<WireRun[]>(`${task(taskId)}/preannotations`)).map(toRun),
    enabled,
    // A run that takes proposals moves: read it again while one is going.
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === 'running' || r.status === 'queued') ? 5000 : false),
  })
}

/** What people decided of each version of a model: everybody's for those who edit the task, only mine otherwise. */
export function useModelStats(taskId: string, enabled = true) {
  return useQuery({
    queryKey: statsKey(taskId),
    queryFn: async (): Promise<ApiStats> => toStats(await api<WireStats>(`${task(taskId)}/preannotations/stats`)),
    enabled,
  })
}

function useRefreshRuns(taskId: string) {
  const client = useQueryClient()
  return () => Promise.all([client.invalidateQueries({ queryKey: runsKey(taskId) }), client.invalidateQueries({ queryKey: statsKey(taskId) })])
}

/** Opens a run: the model and its version are named, and its proposals are sent by the script that runs the model. */
export function useStartRun(taskId: string) {
  const refresh = useRefreshRuns(taskId)
  return useMutation({
    mutationFn: async (input: { model: string; version: string; expected?: number }): Promise<ApiRun> =>
      toRun(await api<WireRun>(`${task(taskId)}/preannotations`, { method: 'POST', json: { model: input.model, version: input.version, ...(input.expected ? { expected: input.expected } : {}) } })),
    onSuccess: refresh,
  })
}

/** The preannotators that answer this kind of task and can read this dataset: mine, and the ones shared with me. */
export function usePreannotators(dataset: string, taskType: string, enabled = true) {
  return useQuery({
    queryKey: ['preannotators', dataset, taskType] as const,
    queryFn: async (): Promise<ApiPreannotator[]> => (await api<WirePreannotator[]>(`/api/preannotators?dataset=${encodeURIComponent(dataset)}&task_type=${encodeURIComponent(taskType)}`)).map(toPreannotator),
    enabled,
    // Whether one is there changes without anybody doing anything here.
    refetchInterval: 15000,
  })
}

/** Gives the task to a preannotator: the platform chooses the rows, it takes them and sends its proposals. */
export function useGiveTask(taskId: string) {
  const refresh = useRefreshRuns(taskId)
  return useMutation({
    mutationFn: async (input: { preannotator: string; params: Record<string, unknown>; selection: { mode: 'unannotated' | 'all' | 'sample'; size?: number }; trained?: { model: string; version: number } }): Promise<ApiRun> =>
      toRun(await api<WireRun>(`${task(taskId)}/preannotations`, { method: 'POST', json: input })),
    onSuccess: refresh,
  })
}

/** The rows of a run that could not be done, and why. */
export function useFailures(runId: string, enabled: boolean) {
  return useQuery({
    queryKey: ['preannotations', 'failures', runId] as const,
    queryFn: async (): Promise<ApiFailedItem[]> => (await api<WireFailedItem[]>(`/api/preannotations/${encodeURIComponent(runId)}/failures`)).map(toFailedItem),
    enabled,
  })
}

/** Lets the rows of the dataset go to preannotators that somebody else runs (or stops it). Those who can edit it. */
export function useAllowExternalPreannotators(dataset: string) {
  const client = useQueryClient()
  const [owner, name] = dataset.split('/')
  return useMutation({
    mutationFn: (allow: boolean) => api<unknown>(`/api/datasets/${encodeURIComponent(owner)}/${encodeURIComponent(name)}`, { method: 'PATCH', json: { allow_external_preannotators: allow } }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['datasets'] }),
  })
}

export function useMoveRun(taskId: string) {
  const refresh = useRefreshRuns(taskId)
  return useMutation({
    mutationFn: async ({ id, status }: { id: string; status: 'running' | 'stopped' | 'done' }): Promise<ApiRun> =>
      toRun(await api<WireRun>(`/api/preannotations/${encodeURIComponent(id)}`, { method: 'PATCH', json: { status } })),
    onSuccess: refresh,
  })
}

/** Deletes a run and its proposals. The answers, the decisions and the statistics stay. */
export function useDeleteRun(taskId: string) {
  const client = useQueryClient()
  const refresh = useRefreshRuns(taskId)
  return useMutation({
    mutationFn: (id: string) => api<void>(`/api/preannotations/${encodeURIComponent(id)}`, { method: 'DELETE' }),
    onSuccess: () => Promise.all([refresh(), client.invalidateQueries({ queryKey: keys.rowsOf(taskId) })]),
  })
}

/** A decision on a proposal changes the rows (the proposal is gone, the answer is there), the progress and the statistics. */
function useDecided(taskId: string) {
  const client = useQueryClient()
  const refresh = useRefreshRuns(taskId)
  return () => Promise.all([refresh(), client.invalidateQueries({ queryKey: keys.rowsOf(taskId) }), client.invalidateQueries({ queryKey: keys.progress(taskId) })])
}

/** "This proposal is right": it becomes my answer, as the model said. */
export function useAcceptProposal(taskId: string) {
  const decided = useDecided(taskId)
  return useMutation({
    mutationFn: async ({ id, decisionMs }: { id: string; decisionMs?: number }): Promise<ApiAnswer> =>
      toAnswer(await api<WireAnswer>(`/api/proposals/${encodeURIComponent(id)}/accept`, { method: 'POST', json: decisionMs === undefined ? {} : { decision_ms: Math.round(decisionMs) } })),
    onSuccess: decided,
  })
}

/** "This proposal is wrong": it is not shown to me again, and it counts against the model. */
export function useRejectProposal(taskId: string) {
  const decided = useDecided(taskId)
  return useMutation({
    mutationFn: ({ id, decisionMs }: { id: string; decisionMs?: number }) =>
      api<{ proposal_id: string }>(`/api/proposals/${encodeURIComponent(id)}/reject`, { method: 'POST', json: decisionMs === undefined ? {} : { decision_ms: Math.round(decisionMs) } }),
    onSuccess: decided,
  })
}
