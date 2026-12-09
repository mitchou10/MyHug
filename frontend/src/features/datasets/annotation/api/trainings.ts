import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { ApiParam } from './types'
import type { WirePlan, WireTrainer, WireTraining } from './wire'

/** A program that trains models and registered itself: what it can train, what it runs on, whether it is there. */
export interface ApiTrainer {
  owner: string
  name: string
  version: string
  description: string
  taskTypes: string[]
  modalities: string[]
  languages: string[]
  hardware: { kind: string; memoryGb: number | null; gpus: number; gpuMemoryGb: number | null }
  maxJobs: number
  maxRows: number | null
  params: ApiParam[]
  shared: boolean
  online: boolean
  left: boolean
}

/** How the rows are held out to be scored: a split of the dataset, or a fraction drawn with a seed (none: the default). */
export type Holdout = { split?: string; fraction?: number; seed?: number; sameAs?: string }

/** What a training would learn from and hold out, counted before it starts: never the answers. */
export interface ApiPlan {
  version: number | null
  trainRows: number
  heldOutRows: number
  labels: Record<string, number>
  tooFew: string[]
  holdout: Record<string, unknown>
  /** Why it would be refused: empty when it can start. */
  problems: string[]
}

export type TrainingStatus = 'queued' | 'running' | 'stopped' | 'done' | 'failed'

export interface ApiTraining {
  id: string
  taskId: string
  status: TrainingStatus
  trainer: string
  trainerVersion: string
  params: Record<string, unknown>
  trainRows: number
  heldOutRows: number
  datasetVersion: number | null
  /** What the trainer says of how it goes: declared by it, the platform measured none of it. */
  step: string
  progress: number | null
  declaredMetrics: Record<string, number>
  history: { at: string; step: string; metrics: Record<string, number> }[]
  logs: string[]
  error: string | null
  /** `owner/name` of the model that gets the result, the number of the version it made, and the evaluation the platform computed. */
  model: string
  version: number | null
  evaluation: string | null
  /** Whether the trainer of a job that waits or goes on is there (null once it is over). */
  trainerOnline: boolean | null
  /** Set by the person when it was launched: a new training is proposed after so many new answers. */
  retrainAfter: number | null
  /** With `retrainAfter`, once it is done: the rows answered since it was counted. */
  newAnswers: number | null
  startedBy: string
  createdAt: string
  startedAt: string | null
  updatedAt: string
}

const toTrainer = (t: WireTrainer): ApiTrainer => ({
  owner: t.owner, name: t.name, version: t.version, description: t.description, taskTypes: t.task_types, modalities: t.modalities, languages: t.languages,
  hardware: { kind: t.hardware.kind, memoryGb: t.hardware.memory_gb, gpus: t.hardware.gpus, gpuMemoryGb: t.hardware.gpu_memory_gb },
  maxJobs: t.max_jobs, maxRows: t.max_rows,
  params: t.params.map((x) => ({ name: x.name, type: x.type as ApiParam['type'], default: x.default, min: x.min, max: x.max, choices: x.choices, description: x.description })),
  shared: t.shared, online: t.online, left: t.left,
})

const toPlan = (p: WirePlan): ApiPlan => ({ version: p.version, trainRows: p.train_rows, heldOutRows: p.held_out_rows, labels: p.labels, tooFew: p.too_few, holdout: p.holdout, problems: p.problems })

export const toTraining = (j: WireTraining): ApiTraining => ({
  id: j.id, taskId: j.task_id, status: j.status as TrainingStatus, trainer: j.trainer, trainerVersion: j.trainer_version, params: j.params,
  trainRows: j.train_rows, heldOutRows: j.held_out_rows, datasetVersion: j.dataset_version, step: j.step, progress: j.progress, declaredMetrics: j.declared_metrics, history: j.history, logs: j.logs,
  error: j.error, model: j.model, version: j.version, evaluation: j.evaluation, trainerOnline: j.trainer_online, retrainAfter: j.retrain_after ?? null, newAnswers: j.new_answers ?? null, startedBy: j.started_by, createdAt: j.created_at, startedAt: j.started_at, updatedAt: j.updated_at,
})

const holdoutBody = (h: Holdout) => ({ ...(h.split ? { split: h.split } : {}), ...(h.fraction !== undefined ? { fraction: h.fraction } : {}), ...(h.seed !== undefined ? { seed: h.seed } : {}), ...(h.sameAs ? { same_as: h.sameAs } : {}) })
const trainingsKey = (taskId: string) => ['trainings', taskId] as const
const task = (id: string) => `/api/tasks/${encodeURIComponent(id)}`

/** The trainers that train this kind of task and can read this dataset: mine, and the ones shared with me. */
export function useTrainers(dataset: string, taskType: string, enabled = true) {
  return useQuery({
    queryKey: ['trainers', dataset, taskType] as const,
    queryFn: async (): Promise<ApiTrainer[]> => (await api<WireTrainer[]>(`/api/trainers?dataset=${encodeURIComponent(dataset)}&task_type=${encodeURIComponent(taskType)}`)).map(toTrainer),
    enabled,
    // Whether one is there changes without anybody doing anything here.
    refetchInterval: 15000,
  })
}

/** What a training would use, counted for this way of holding out rows: read again when it changes. */
export function usePlan(taskId: string, holdout: Holdout, enabled = true) {
  return useQuery({
    queryKey: ['trainings', 'plan', taskId, holdout] as const,
    queryFn: async (): Promise<ApiPlan> => toPlan(await api<WirePlan>(`${task(taskId)}/trainings/plan`, { method: 'POST', json: holdoutBody(holdout) })),
    enabled,
  })
}

/** The trainings of a task, the latest first. Read again while one waits or goes on. */
export function useTrainings(taskId: string, enabled = true) {
  return useQuery({
    queryKey: trainingsKey(taskId),
    queryFn: async (): Promise<ApiTraining[]> => (await api<WireTraining[]>(`${task(taskId)}/trainings`)).map(toTraining),
    enabled,
    refetchInterval: (q) => (q.state.data?.some((j) => j.status === 'queued' || j.status === 'running') ? 5000 : false),
  })
}

export function useStartTraining(taskId: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (input: { trainer: string; params: Record<string, unknown>; holdout: Holdout; model?: string; retrainAfter?: number }): Promise<ApiTraining> =>
      toTraining(await api<WireTraining>(`${task(taskId)}/trainings`, { method: 'POST', json: { trainer: input.trainer, params: input.params, holdout: holdoutBody(input.holdout), ...(input.model ? { model: input.model } : {}), ...(input.retrainAfter ? { retrain_after: input.retrainAfter } : {}) } })),
    onSuccess: () => client.invalidateQueries({ queryKey: trainingsKey(taskId) }),
  })
}

/** Lets the rows and the answers of the dataset go to trainers that somebody else runs (or stops it). Those who can edit it. */
export function useAllowExternalTrainers(dataset: string) {
  const client = useQueryClient()
  const [owner, name] = dataset.split('/')
  return useMutation({
    mutationFn: (allow: boolean) => api<unknown>(`/api/datasets/${encodeURIComponent(owner)}/${encodeURIComponent(name)}`, { method: 'PATCH', json: { allow_external_trainers: allow } }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['datasets'] }),
  })
}

export function useStopTraining(taskId: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (id: string): Promise<ApiTraining> => toTraining(await api<WireTraining>(`/api/trainings/${encodeURIComponent(id)}/stop`, { method: 'POST' })),
    onSuccess: () => client.invalidateQueries({ queryKey: trainingsKey(taskId) }),
  })
}
