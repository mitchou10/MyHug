import type { Dataset, Modality } from '../mockData'
import type { WireDataset, WireDatasetRows, WireDatasetSummary } from './wire'

/** What the screens read of a dataset: the shape of the first screens, filled from the API. */
export function toDataset(wire: WireDatasetSummary | WireDataset): Dataset {
  const full = wire as Partial<WireDataset>
  return {
    id: wire.id,
    owner: wire.owner,
    name: wire.name,
    description: wire.description,
    modality: wire.modality as Modality,
    language: wire.language,
    license: wire.license,
    tags: wire.tags,
    rows: wire.rows ?? 0,
    sizeMb: wire.size_bytes / 1024 ** 2,
    downloads: wire.downloads,
    likes: wire.likes,
    liked: wire.liked,
    updatedAt: wire.updated_at.slice(0, 10),
    // The files of a version are its splits: one entry each, with the rows it holds.
    files: (full.splits ?? []).map((s) => ({ path: `data/${s.name}`, sizeMb: 0, rows: s.rows })),
    columns: (full.columns ?? []).map((c) => c.name),
    sample: [],
    card: full.card ?? '',
    canEdit: full.can_edit ?? false,
    visibility: wire.visibility,
    allowExternalPreannotators: wire.allow_external_preannotators ?? false,
    allowExternalTrainers: wire.allow_external_trainers ?? false,
    fromApi: true,
  }
}

/** The cells of a page of rows, as the viewers show them: text or numbers. */
export const toSample = (rows: WireDatasetRows): (string | number)[][] =>
  (rows.rows as unknown[][]).map((row) => row.map((cell) => (typeof cell === 'number' ? cell : cell === null || cell === undefined ? '' : String(cell))))
