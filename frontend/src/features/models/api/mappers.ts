import type { TaskType } from '../../datasets/annotation/store'
import type { Modality } from '../../datasets/mockData'
import type { CodeRef, CodeState, Contract, ContractField, Hardware, Member, Model, ModelFile, ModelRuntime, ModelVersion, Provenance, TrainedOn, TrainedOnDataset, VersionStatus } from '../types'
import type { WireCode, WireContractField, WireRuntime, WireFile, WireMember, WireModel, WireModelSummary, WireTrainedOn, WireTrainedOnDataset, WireVersion } from './wire'

export function toModel(wire: WireModelSummary | WireModel): Model {
  const full = wire as Partial<WireModel>
  return {
    id: wire.id,
    owner: wire.owner,
    name: wire.name,
    address: `${wire.owner}/${wire.name}`,
    description: wire.description,
    tasks: wire.tasks as TaskType[],
    inputs: wire.inputs as Modality[],
    library: wire.library,
    languages: wire.languages,
    license: wire.license,
    tags: wire.tags,
    visibility: wire.visibility,
    codeUrl: wire.code_url,
    parameters: wire.parameters,
    trainedOn: wire.trained_on ?? [],
    online: wire.online ?? false,
    servedVersions: wire.served_versions ?? [],
    hasRuntimes: wire.has_runtimes ?? false,
    allowExternalRuntimes: wire.allow_external_runtimes ?? false,
    downloads: wire.downloads,
    likes: wire.likes,
    liked: wire.liked,
    version: wire.version,
    sizeBytes: wire.size_bytes,
    createdByUsername: wire.created_by_username,
    createdAt: wire.created_at,
    updatedAt: wire.updated_at,
    card: full.card ?? '',
    canEdit: full.can_edit ?? false,
    serving: full.serving ? { kind: full.serving.kind, input: full.serving.input as Modality, output: full.serving.output } : null,
  }
}

const toCode = (code: WireCode): CodeRef => ({
  url: code.url,
  ref: code.ref,
  refKind: code.ref_kind,
  path: code.path,
  entrypoint: code.entrypoint,
  sha: code.sha,
  state: code.state as CodeState,
  error: code.error,
  treeUrl: code.tree_url ?? null,
})

const toHardware = (h: Record<string, unknown>): Hardware => ({
  device: (h.device as Hardware['device']) ?? 'other', cpu: (h.cpu as string) ?? null, cpuCores: (h.cpu_cores as number) ?? null, ramGb: (h.ram_gb as number) ?? null,
  gpus: ((h.gpus ?? []) as { name: string; memory_gb?: number }[]).map((g) => ({ name: g.name, memoryGb: g.memory_gb ?? null })), os: (h.os as string) ?? null, runtime: (h.runtime as string) ?? null,
})

/** The provenance is a free object on the wire (its keys are the platform's): read what the page shows, no more. */
const toProvenance = (p: Record<string, unknown>): Provenance => {
  const declared = (p.declared ?? {}) as Record<string, unknown>
  return {
    trainingJob: String(p.training_job ?? ''), dataset: String(p.dataset ?? ''), datasetVersion: (p.dataset_version as number | null) ?? null, task: String(p.task ?? ''),
    trainRows: Number(p.train_rows ?? 0), heldOutRows: Number(p.held_out_rows ?? 0), holdout: (p.holdout ?? {}) as Provenance['holdout'], params: (p.params ?? {}) as Record<string, unknown>,
    trainer: String(p.trainer ?? ''), trainerVersion: String(p.trainer_version ?? ''),
    declared: {
      seconds: declared.seconds as number | undefined, energyKwh: declared.energy_kwh as number | undefined,
      hardware: declared.hardware ? toHardware(declared.hardware as Record<string, unknown>) : undefined, metrics: (declared.metrics ?? {}) as Record<string, number>,
    },
  }
}

const toField = (f: WireContractField): ContractField => ({ name: f.name, kind: f.kind, shape: f.shape ?? null, columns: f.columns ?? null, note: f.note ?? '' })
const toContract = (c: NonNullable<WireVersion['contract']>): Contract => {
  const out = c.output ?? { fields: [], task: null, labels: null, value: null }
  return {
    input: (c.input ?? []).map(toField),
    output: { fields: (out.fields ?? []).map(toField), task: out.task ?? null, labels: out.labels ?? null, value: out.value ? toField(out.value) : null },
    params: (c.params ?? []).map((p) => ({ name: p.name, type: p.type, default: p.default ?? null, min: p.min ?? null, max: p.max ?? null, choices: p.choices ?? [], description: p.description ?? '' })),
  }
}

export const toVersion = (version: WireVersion): ModelVersion => ({
  number: version.number,
  status: version.status as VersionStatus,
  error: version.error,
  sizeBytes: version.size_bytes,
  message: version.message,
  servable: version.servable,
  code: version.code && toCode(version.code),
  provenance: version.provenance ? toProvenance(version.provenance) : null,
  standsOn: (version.stands_on ?? 'weights') as ModelVersion['standsOn'],
  label: version.label ?? null,
  contract: version.contract ? toContract(version.contract) : null,
  headline: version.headline ? { ...version.headline } : null,
  trainedOn: (version.trained_on ?? []).map(toTrainedOn),
  hyperparameters: version.hyperparameters ?? null,
  createdByUsername: version.created_by_username,
  createdAt: version.created_at,
})

export const toFile = (file: WireFile): ModelFile => ({
  path: file.path,
  sizeBytes: file.size_bytes,
  sha256: file.sha256,
  contentType: file.content_type,
})

export const toMember = (member: WireMember): Member => ({
  userId: member.user_id,
  role: member.role,
  addedBy: member.added_by,
  createdAt: member.created_at,
})

export const toTrainedOn = (l: WireTrainedOn): TrainedOn => ({
  dataset: l.dataset ?? null, private: l.private, version: l.version, split: l.split ?? null, task: l.task ?? null, annotation: l.annotation ?? null, rows: l.rows ?? null, role: l.role,
})

export const toTrainedOnDataset = (l: WireTrainedOnDataset): TrainedOnDataset => ({
  model: l.model, version: l.version, label: l.label ?? null, description: l.description, tasks: l.tasks, datasetVersion: l.dataset_version,
  split: l.split ?? null, task: l.task ?? null, annotation: l.annotation ?? null, rows: l.rows ?? null, role: l.role, createdAt: l.created_at,
})

export const toRuntime = (r: WireRuntime): ModelRuntime => ({
  name: r.name,
  owner: r.owner,
  versions: r.versions,
  serves: r.serves,
  online: r.online,
  left: r.left,
  registeredAt: r.registered_at,
  lastSeenAt: r.last_seen_at,
  hardware: r.hardware ? { kind: r.hardware.kind ?? 'cpu', gpus: r.hardware.gpus ?? null, memoryGb: r.hardware.memory_gb ?? null, gpuMemoryGb: r.hardware.gpu_memory_gb ?? null } : null,
  maxCalls: r.max_calls ?? null,
  codeVersion: r.code_version || null,
  calls: r.calls ?? null,
})
