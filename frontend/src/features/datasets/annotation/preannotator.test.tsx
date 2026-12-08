import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset, SeedTask } from '@/test/fakeDatasetsApi'
import { bob, renderApp, stubBackend } from '@/test/render'
import type { ApiParam, ApiRun } from './api/types'
import { paramsOf } from './PreannotatorPicker'
import { queueProgress, secondsLeft } from './queueProgress'

const REVIEWS: SeedDataset = {
  owner: 'bob', name: 'reviews', description: 'Movie reviews.', columns: ['text', 'label'],
  splits: { train: [['Great film', 'p'], ['Bad film', 'n'], ['So-so film', 'm']] },
}
const SENTIMENT: SeedTask = { dataset: 'bob/reviews', name: 'Sentiment', labels: ['positive', 'negative'], createdBy: 'bob' }
const THRESHOLD = { name: 'threshold', type: 'number', default: 0.5, min: 0, max: 1, choices: [], description: 'How sure' }

async function open() {
  const backend = stubBackend(bob, undefined, { datasets: [REVIEWS], tasks: [SENTIMENT] })
  const router = renderApp('/datasets/bob/reviews')
  await screen.findByRole('button', { name: 'Open the user menu' })
  const task = backend.datasets.tasks[0]
  return { ...backend, router, task }
}
async function dialog(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  const card = (await screen.findByText('Sentiment')).closest('[data-slot="card"]') as HTMLElement
  await user.click(within(card).getByRole('button', { name: 'Pre-annotation' }))
  return screen.findByRole('dialog')
}

it('lists the preannotators that answer the task, shows who is there, and chooses only one that is', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addPreannotator({ owner: 'bob', name: 'mood', version: '1.2', params: [THRESHOLD], description: 'Counts the good words' })
  b.datasets.addPreannotator({ owner: 'bob', name: 'asleep', online: false })
  b.datasets.addPreannotator({ owner: 'bob', name: 'entities', taskTypes: ['ner'] }) // not for this task
  b.task.decisions.push({ proposal_id: 'p', run_id: 'r', annotator: 'bob', outcome: 'accepted', model: 'mood', version: '1.2', edit_score: 0, decision_ms: null })
  const d = await dialog(user)
  expect(await within(d).findByText('bob/mood')).toBeInTheDocument()
  expect(within(d).getByText('Counts the good words')).toBeInTheDocument()
  expect(within(d).queryByText('ada/entities')).not.toBeInTheDocument()
  expect(within(d).getByText(/1\.2: 1 decisions · 100 % kept as it was/)).toBeInTheDocument()
  expect(within(d).getByText('Online')).toBeInTheDocument()
  expect(within(d).getByText('Offline')).toBeInTheDocument()
  expect(within(d).getByRole('radio', { name: 'bob/asleep' })).toBeDisabled()
  expect(within(d).queryByRole('button', { name: 'Start' })).not.toBeInTheDocument() // nothing chosen yet
})

it('says how to start one when none is there', async () => {
  const user = userEvent.setup()
  await open()
  const d = await dialog(user)
  expect(await within(d).findByText(/No preannotator for classification is registered yet/)).toBeInTheDocument()
  expect(within(d).getByRole('link', { name: 'How to write and start one' })).toHaveAttribute('href', expect.stringContaining('sdk/README.md'))
})

it('turns the parameters it declares into a form and gives it the task', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addPreannotator({ owner: 'bob', name: 'mood', params: [THRESHOLD, { name: 'lang', type: 'choice', default: 'en', min: null, max: null, choices: ['en', 'fr'], description: '' }, { name: 'strict', type: 'boolean', default: false, min: null, max: null, choices: [], description: '' }] })
  const d = await dialog(user)
  await user.click(await within(d).findByRole('radio', { name: 'bob/mood' }))
  const threshold = within(d).getByLabelText(/threshold/)
  expect(threshold).toHaveValue(0.5) // the default
  expect(threshold).toHaveAttribute('max', '1')
  await user.clear(threshold)
  await user.type(threshold, '0.8')
  await user.selectOptions(within(d).getByLabelText(/lang/), 'fr')
  await user.click(within(d).getByLabelText(/strict/))
  await user.selectOptions(within(d).getByLabelText('Rows'), 'sample')
  expect(within(d).getByRole('button', { name: 'Start' })).toBeDisabled() // a sample has a size
  await user.type(within(d).getByLabelText('How many rows'), '2')
  await user.click(within(d).getByRole('button', { name: 'Start' }))
  const run = await within(d).findByTestId('run')
  expect(within(run).getByText('bob/mood')).toBeInTheDocument()
  expect(b.task.runs[0]).toMatchObject({ preannotator: 'bob/mood', params: { threshold: 0.8, lang: 'fr', strict: true }, selection: { mode: 'sample', size: 2 } })
  expect(within(run).getByText('0 / 2 rows done')).toBeInTheDocument()
})

it('follows a run given to a preannotator: progress, rows that failed and why, and a preannotator that went away', async () => {
  const user = userEvent.setup()
  const b = await open()
  const run = b.datasets.addRun(b.task.wire.id, { model: 'mood', version: '1.0' })
  Object.assign(run, { preannotator: 'bob/mood', status: 'running', expected: 10, queue: { todo: 4, leased: 2, done: 3, failed: 1 }, preannotator_online: false, created_at: new Date(Date.now() - 60_000).toISOString() })
  b.datasets.failures.set(run.id, [{ split: 'train', row_index: 7, tries: 3, message: 'The preannotator did not answer in time' }])
  const d = await dialog(user)
  const card = await within(d).findByTestId('run')
  expect(within(card).getByText(/4 \/ 10 rows done/)).toBeInTheDocument()
  expect(within(card).getByText(/about \d+ (s|min) left/)).toBeInTheDocument()
  expect(within(card).getByRole('alert')).toHaveTextContent('bob/mood has not been heard of for a while')
  await user.click(within(card).getByText('1 rows could not be done'))
  expect(await within(card).findByText(/The preannotator did not answer in time/)).toBeInTheDocument()
  expect(within(card).queryByRole('button', { name: 'Finish' })).not.toBeInTheDocument() // it finishes by itself
})

it('stops a run given to a preannotator and resumes it; a failed one says why', async () => {
  const user = userEvent.setup()
  const b = await open()
  const run = b.datasets.addRun(b.task.wire.id, { model: 'mood' })
  Object.assign(run, { preannotator: 'bob/mood', status: 'queued', queue: { todo: 5, leased: 0, done: 0, failed: 0 }, preannotator_online: true })
  const broken = b.datasets.addRun(b.task.wire.id, { model: 'old', status: 'failed' })
  Object.assign(broken, { preannotator: 'bob/old', error: 'Not one row could be done', queue: { todo: 0, leased: 0, done: 0, failed: 5 } })
  const d = await dialog(user)
  await user.click(await within(d).findByRole('button', { name: 'Stop' }))
  await waitFor(() => expect(run.status).toBe('stopped'))
  await user.click(await within(d).findByRole('button', { name: 'Resume' }))
  await waitFor(() => expect(run.status).toBe('running'))
  expect(await within(d).findByText('Not one row could be done')).toBeInTheDocument()
  const oldCard = within(d).getAllByTestId('run').find((c) => within(c).queryByText('bob/old'))!
  expect(within(oldCard).queryByRole('button', { name: 'Resume' })).not.toBeInTheDocument() // a failed run is not resumed
})

const param = (over: Partial<ApiParam>): ApiParam => ({ name: 'p', type: 'string', default: null, min: null, max: null, choices: [], description: '', ...over })

it('sends the parameters with their types and leaves out what is empty', () => {
  const params = [param({ name: 'n', type: 'integer' }), param({ name: 'x', type: 'number' }), param({ name: 'b', type: 'boolean' }), param({ name: 's' }), param({ name: 'blank' })]
  expect(paramsOf(params, { n: '3', x: '0.5', b: true, s: 'text', blank: '' })).toEqual({ n: 3, x: 0.5, b: true, s: 'text' })
  expect(paramsOf(params, { n: '', x: '', b: false, s: '', blank: '' })).toEqual({ b: false })
})

const run = (over: Partial<ApiRun>) => ({ status: 'running', createdAt: '2026-12-08T10:00:00Z', queue: { todo: 6, leased: 0, done: 4, failed: 0 }, ...over }) as ApiRun

it('tells how far a run is and, from its pace, how long is left', () => {
  expect(queueProgress(run({}))).toEqual({ finished: 4, total: 10, share: 40 })
  expect(queueProgress(run({ queue: null }))).toBeNull()
  const now = Date.parse('2026-12-08T10:01:00Z') // 4 rows in 60 s: 6 left, 90 s
  expect(secondsLeft(run({}), now)).toBe(90)
  expect(secondsLeft(run({ status: 'stopped' }), now)).toBeNull()
  expect(secondsLeft(run({ queue: { todo: 10, leased: 0, done: 0, failed: 0 } }), now)).toBeNull() // no pace yet
  expect(secondsLeft(run({ queue: { todo: 0, leased: 0, done: 10, failed: 0 } }), now)).toBeNull() // nothing left
})

it('does not give the rows to a preannotator somebody else runs, unless the dataset allows it', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addPreannotator({ owner: 'ada', name: 'theirs', shared: true })
  const d = await dialog(user)
  const theirs = await within(d).findByRole('radio', { name: 'ada/theirs' })
  expect(theirs).toBeDisabled()
  expect(within(d).getByText(/Run by somebody else: the rows of bob's dataset do not go to it/)).toBeInTheDocument()
  expect(within(d).getByText(/None of them can be used/)).toBeInTheDocument()
  await user.click(within(d).getByLabelText(/Let preannotators run by others read this dataset/))
  await waitFor(() => expect(b.datasets.datasets[0].wire.allow_external_preannotators).toBe(true))
  await waitFor(() => expect(within(d).getByRole('radio', { name: 'ada/theirs' })).toBeEnabled())
  await user.click(within(d).getByRole('radio', { name: 'ada/theirs' }))
  await user.click(within(d).getByRole('button', { name: 'Start' }))
  expect(await within(d).findByTestId('run')).toHaveTextContent('ada/theirs')
})

it('says what ran the proposals: the preannotator, its version and the parameters of the run', async () => {
  const b = await open()
  const run = b.datasets.addRun(b.task.wire.id, { model: 'mood', version: '1.2' })
  Object.assign(run, { preannotator: 'bob/mood', params: { threshold: 0.8, lang: 'fr' } })
  b.datasets.addProposal(run.id, 'train', 0, { label_id: b.task.wire.labels[0].id }, 0.9)
  b.router.navigate(`/datasets/bob/reviews/annotate/${b.task.wire.id}`)
  expect(await screen.findByText('Proposal from bob/mood 1.2')).toBeInTheDocument()
  expect(screen.getByText('Parameters: threshold=0.8, lang=fr')).toBeInTheDocument()
})
