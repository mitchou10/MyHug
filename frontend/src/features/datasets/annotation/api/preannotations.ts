import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { toAnswer, toRun, toStats } from './mappers'
import { keys } from './tasks'
import type { ApiAnswer, ApiRun, ApiStats } from './types'
import type { WireAnswer, WireRun, WireStats } from './wire'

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
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === 'running') ? 5000 : false),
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
