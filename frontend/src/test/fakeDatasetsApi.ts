/**
 * The datasets and their tasks of annotation in memory, with the rules of the real API: what a person sees (a private
 * dataset that is not theirs is a 404), the filters and the pages of the list, the rows of a split, who may make a task
 * and change its labels, the answers (one per person and row, replaced when sent again), a closed task that refuses
 * answers, the progress. The screens are tested against it, the real backend against its own tests.
 */
import type { WireDataset, WirePage } from '@/features/datasets/api/wire'
import type { WireAnswer, WireProgress, WireTask } from '@/features/datasets/annotation/api/wire'
import { Reply, type FakeUser } from './fakeFeedbackApi'

const T = '2026-11-01T09:00:00Z'
const fail = (status: number, detail: string) => new Reply(status, { detail })

export interface SeedDataset {
  owner: string
  name: string
  description?: string
  modality?: WireDataset['modality']
  visibility?: 'public' | 'private'
  downloads?: number
  likes?: number
  tags?: string[]
  /** The columns, and the rows of each split (an array of cells per row). */
  columns?: string[]
  splits?: Record<string, unknown[][]>
}

export interface SeedTask {
  dataset: string
  name: string
  labels?: string[]
  textColumn?: string
  status?: 'open' | 'closed'
  createdBy?: string
}

interface StoredDataset { wire: WireDataset; rows: Record<string, unknown[][]> }
interface StoredTask { wire: WireTask; answers: Map<string, WireAnswer> }

export interface FakeDatasetsApi {
  handle: (url: string, init?: RequestInit) => Reply | undefined
  datasets: StoredDataset[]
  tasks: StoredTask[]
  /** Answers a call instead of the server (a failure, a slow call...): nothing, and the server answers as it should. */
  intercept: ((url: string, init?: RequestInit) => Reply | undefined) | null
  /** Makes a task, as the server would hold it. */
  addTask: (seed: SeedTask) => WireTask
}

let counter = 0
const uuid = () => `00000000-0000-4000-8000-${String(++counter).padStart(12, '0')}`

const DEFAULT_ROWS = [
  ['Un chef-d’œuvre, je recommande !', 'positive'], ['Scénario faible et trop long.', 'negative'], ['Belle photographie, rythme inégal.', 'positive'],
]

const build = (seed: SeedDataset): StoredDataset => {
  const splits = seed.splits ?? { train: DEFAULT_ROWS }
  const columns = seed.columns ?? ['text', 'label']
  const rows = Object.values(splits).reduce((sum, r) => sum + r.length, 0)
  return {
    rows: splits,
    wire: {
      id: uuid(), owner: seed.owner, name: seed.name, description: seed.description ?? '', modality: seed.modality ?? 'text', language: 'fr', license: 'mit',
      tags: seed.tags ?? [], visibility: seed.visibility ?? 'public', downloads: seed.downloads ?? 0, likes: seed.likes ?? 0, liked: false, version: 1, rows,
      size_bytes: 3 * 1024 ** 2, created_by: 'u-0', created_by_username: seed.owner, created_at: T, updated_at: T, card: '# Card', can_edit: false,
      processing: null, splits: Object.entries(splits).map(([name, r]) => ({ name, rows: r.length, files: 1 })), columns: columns.map((name) => ({ name, dtype: 'string' })),
    },
  }
}

export function createFakeDatasetsApi(user: FakeUser | null, seed: SeedDataset[] = [], tasks: SeedTask[] = []): FakeDatasetsApi {
  const datasets = seed.map(build)
  const stored: StoredTask[] = []
  const api: FakeDatasetsApi = {
    handle, datasets, tasks: stored, intercept: null,
    addTask: (task) => {
      const found = datasets.find((s) => `${s.wire.owner}/${s.wire.name}` === task.dataset)!
      const wire: WireTask = {
        id: uuid(), dataset: task.dataset, name: task.name, type: 'classification', status: task.status ?? 'open', config: { text_column: task.textColumn ?? 'text' },
        labels: (task.labels ?? []).map((name, position) => ({ id: uuid(), name, description: '', position })), created_by_username: task.createdBy ?? found.wire.owner,
        created_at: T, can_edit: false, can_annotate: true,
      }
      stored.push({ wire, answers: new Map() })
      return wire
    },
  }
  tasks.forEach(api.addTask)

  const canSee = (s: StoredDataset) => s.wire.visibility === 'public' || (!!user && (s.wire.owner === user.username || user.is_admin))
  const canEdit = (s: StoredDataset) => !!user && (s.wire.owner === user.username || user.is_admin)
  const find = (owner: string, name: string) => datasets.find((s) => s.wire.owner === owner && s.wire.name === name)
  const datasetOf = (t: StoredTask) => find(...(t.wire.dataset.split('/') as [string, string]))!
  const view = (s: StoredDataset): WireDataset => ({ ...s.wire, can_edit: canEdit(s) })
  const taskView = (t: StoredTask): WireTask => ({ ...t.wire, can_edit: canEdit(datasetOf(t)), can_annotate: !!user && t.wire.status === 'open' })
  const visibleTask = (id: string) => {
    const t = stored.find((x) => x.wire.id === id)
    return t && canSee(datasetOf(t)) ? t : undefined
  }
  const splitsOf = (s: StoredDataset) => Object.keys(s.rows)
  const pick = (s: StoredDataset, wanted: string | null) => (wanted && s.rows[wanted] ? wanted : splitsOf(s).includes('train') ? 'train' : splitsOf(s)[0])
  const textOf = (t: StoredTask, s: StoredDataset, row: unknown[]) => String(row[s.wire.columns!.findIndex((c) => c.name === (t.wire.config as { text_column: string }).text_column)] ?? '')

  function handle(url: string, init: RequestInit = {}): Reply | undefined {
    const instead = api.intercept?.(url, init)
    if (instead) return instead
    const method = (init.method ?? 'GET').toUpperCase()
    const [path, query = ''] = url.split('?')
    const params = new URLSearchParams(query)
    const body = () => JSON.parse(String(init.body)) as Record<string, any> // eslint-disable-line @typescript-eslint/no-explicit-any
    if (!path.startsWith('/api/datasets') && !path.startsWith('/api/tasks')) return undefined
    if (!user) return fail(401, 'Not authenticated')

    if (path === '/api/datasets' && method === 'GET') {
      const limit = Number(params.get('limit') ?? 12)
      const offset = Number(params.get('offset') ?? 0)
      const q = (params.get('q') ?? '').toLowerCase()
      const sort = params.get('sort') ?? 'downloads'
      const found = datasets
        .filter(canSee)
        .map(view)
        .filter((d) => (!q || `${d.owner}/${d.name} ${d.description} ${d.tags.join(' ')}`.toLowerCase().includes(q)) && (!params.get('modality') || d.modality === params.get('modality')))
        .sort((a, b) => (sort === 'likes' ? b.likes - a.likes : sort === 'updated' ? b.updated_at.localeCompare(a.updated_at) : b.downloads - a.downloads))
      const page: WirePage<WireDataset> = { items: found.slice(offset, offset + limit), total: found.length, limit, offset }
      return new Reply(200, page)
    }

    const one = path.match(/^\/api\/datasets\/([^/]+)\/([^/]+)(\/.*)?$/)
    if (one) {
      const s = find(decodeURIComponent(one[1]), decodeURIComponent(one[2]))
      // A dataset that is private and not yours does not exist, as far as you can tell.
      if (!s || !canSee(s)) return fail(404, 'This dataset does not exist')
      const rest = one[3] ?? ''
      if (rest === '') return new Reply(200, view(s))
      if (rest === '/rows') {
        const split = pick(s, params.get('split'))
        const limit = Number(params.get('limit') ?? 10)
        const offset = Number(params.get('offset') ?? 0)
        const all = s.rows[split] ?? []
        return new Reply(200, { split, splits: splitsOf(s), columns: s.wire.columns, rows: all.slice(offset, offset + limit), total: all.length, limit, offset })
      }
      if (rest === '/tasks' && method === 'GET') return new Reply(200, stored.filter((t) => datasetOf(t) === s).map(taskView))
      if (rest === '/tasks' && method === 'POST') {
        if (!canEdit(s)) return fail(403, 'You cannot change this dataset')
        const data = body()
        if (!s.wire.columns!.some((c) => c.name === data.text_column)) return fail(422, `The dataset has no column '${data.text_column}'`)
        const wire = api.addTask({ dataset: `${s.wire.owner}/${s.wire.name}`, name: data.name, textColumn: data.text_column, labels: [], createdBy: user.username })
        const task = stored.find((t) => t.wire.id === wire.id)!
        task.wire.labels = (data.labels as { name: string; description?: string }[]).map((l, position) => ({ id: uuid(), name: l.name, description: l.description ?? '', position }))
        return new Reply(201, taskView(task))
      }
      return undefined
    }

    const route = path.match(/^\/api\/tasks\/([^/]+)(\/.*)?$/)
    if (!route) return undefined
    const task = visibleTask(route[1])
    if (!task) return fail(404, 'This task does not exist')
    const dataset = datasetOf(task)
    const rest = route[2] ?? ''

    if (rest === '') {
      if (method === 'GET') return new Reply(200, taskView(task))
      if (!canEdit(dataset)) return fail(403, 'You cannot change this task')
      if (method === 'DELETE') { stored.splice(stored.indexOf(task), 1); return new Reply(204) }
      const data = body()
      if (data.name) task.wire.name = data.name
      if (data.status) task.wire.status = data.status
      return new Reply(200, taskView(task))
    }

    const label = rest.match(/^\/labels(?:\/([^/]+))?$/)
    if (label) {
      if (!canEdit(dataset)) return fail(403, 'You cannot change this task')
      const labels = task.wire.labels
      if (method === 'POST') {
        const data = body()
        if (labels.some((l) => l.name.toLowerCase() === String(data.name).toLowerCase())) return fail(409, 'A label with this name already exists')
        const added = { id: uuid(), name: data.name, description: data.description ?? '', position: labels.length }
        labels.push(added)
        return new Reply(201, added)
      }
      const found = labels.find((l) => l.id === label[1])
      if (!found) return fail(404, 'This label does not exist')
      if (method === 'PATCH') {
        const data = body()
        if (data.name && labels.some((l) => l !== found && l.name.toLowerCase() === String(data.name).toLowerCase())) return fail(409, 'A label with this name already exists')
        Object.assign(found, { ...(data.name ? { name: data.name } : {}), ...(data.description !== undefined && data.description !== null ? { description: data.description } : {}) })
        return new Reply(200, found)
      }
      // Deleting a label does not touch the answers that used it: they keep it, it is only gone from the list.
      task.wire.labels = labels.filter((l) => l !== found).map((l, position) => ({ ...l, position }))
      return new Reply(204)
    }

    if (rest === '/rows' && method === 'GET') {
      const split = pick(dataset, params.get('split'))
      const limit = Number(params.get('limit') ?? 20)
      const offset = Number(params.get('offset') ?? 0)
      const all = dataset.rows[split] ?? []
      const rows = all.slice(offset, offset + limit).map((row, i) => ({ row_index: offset + i, text: textOf(task, dataset, row), mine: task.answers.get(`${split}/${offset + i}`) ?? null }))
      return new Reply(200, { split, splits: splitsOf(dataset), total: all.length, rows })
    }

    const annotation = rest.match(/^\/rows\/([^/]+)\/(\d+)\/annotation$/)
    if (annotation) {
      const key = `${decodeURIComponent(annotation[1])}/${annotation[2]}`
      if (task.wire.status === 'closed') return fail(409, 'This task is closed')
      if (method === 'DELETE') { task.answers.delete(key); return new Reply(204) }
      const data = body()
      if (data.label_id && !task.wire.labels.some((l) => l.id === data.label_id)) return fail(422, 'This label does not exist')
      const answer: WireAnswer = {
        split: decodeURIComponent(annotation[1]), row_index: Number(annotation[2]), status: data.status ?? 'submitted', source: 'human', label_id: data.label_id ?? null,
        reason: data.reason ?? null, version_number: 1, updated_at: `2026-11-02T09:00:${String(task.answers.size).padStart(2, '0')}Z`,
      }
      task.answers.set(key, answer)
      return new Reply(200, answer)
    }

    if (rest === '/progress') {
      const total = Object.values(dataset.rows).reduce((sum, r) => sum + r.length, 0)
      const mine = [...task.answers.values()]
      const progress: WireProgress = {
        total, mine: mine.length, mine_submitted: mine.filter((a) => a.status === 'submitted').length, answered_rows: mine.length, annotators: mine.length ? 1 : 0,
        by_label: task.wire.labels.map((l) => ({ label_id: l.id, answers: mine.filter((a) => a.label_id === l.id).length })).filter((b) => b.answers > 0),
      }
      return new Reply(200, progress)
    }
    return undefined
  }
  return api
}
