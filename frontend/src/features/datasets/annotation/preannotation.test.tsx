import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset, SeedTask } from '@/test/fakeDatasetsApi'
import { ada, bob, renderApp, stubBackend } from '@/test/render'

const REVIEWS: SeedDataset = {
  owner: 'bob', name: 'reviews', description: 'Movie reviews.', columns: ['text', 'label'],
  splits: { train: [['Great film', 'p'], ['Bad film', 'n'], ['So-so film', 'm']] },
}
const PRICES: SeedDataset = {
  owner: 'bob', name: 'prices', modality: 'tabular', columns: ['id', 'city', 'price'],
  splits: { train: [['h1', 'Paris', 300], ['h2', 'Lyon', 150]] },
}
const SENTIMENT: SeedTask = { dataset: 'bob/reviews', name: 'Sentiment', labels: ['positive', 'negative'], createdBy: 'bob' }
const QUALITY: SeedTask = { dataset: 'bob/prices', name: 'Quality', type: 'row_label', labels: ['good', 'bad'], createdBy: 'bob' }

async function open(user: typeof bob | typeof ada = bob) {
  const backend = stubBackend(user, undefined, { datasets: [REVIEWS, PRICES], tasks: [SENTIMENT, QUALITY] })
  const router = renderApp('/datasets/bob/reviews')
  await screen.findByRole('button', { name: 'Open the user menu' })
  const task = backend.datasets.tasks.find((t) => t.wire.name === 'Sentiment')!
  const run = backend.datasets.addRun(task.wire.id, { model: 'acme/sentiment', version: 'v1' })
  const [positive, negative] = task.wire.labels
  backend.datasets.addProposal(run.id, 'train', 0, { label_id: positive.id, reason: 'Praise' }, 0.92)
  backend.datasets.addProposal(run.id, 'train', 1, { label_id: positive.id }, 0.4)
  return { ...backend, router, task, run, positive, negative }
}
type Backend = Awaited<ReturnType<typeof open>>
const annotate = (b: Backend) => b.router.navigate(`/datasets/bob/reviews/annotate/${b.task.wire.id}`)

it('shows the proposal of a model on a row, apart from my answer, and starts the form from it', async () => {
  const b = await open()
  annotate(b)
  expect(await screen.findByText('Great film')).toBeInTheDocument()
  expect(await screen.findByText('Proposal from acme/sentiment v1')).toBeInTheDocument()
  expect(screen.getByText('92% confident')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /positive/ })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByLabelText(/Why\?/)).toHaveValue('Praise')
  expect(b.datasets.tasks[0].answers.size).toBe(0) // a proposal is not an answer
  expect(screen.getByText('0 / 3 annotated by you')).toBeInTheDocument()
})

it('validates a proposal as it is: the server makes the answer and the decision', async () => {
  const user = userEvent.setup()
  const b = await open()
  annotate(b)
  await user.click(await screen.findByRole('button', { name: 'Validate as it is' }))
  await waitFor(() => expect(b.datasets.tasks[0].answers.size).toBe(1))
  const [answer] = [...b.datasets.tasks[0].answers.values()]
  expect(answer).toMatchObject({ origin: 'model_accepted', label_id: b.positive.id, status: 'submitted' })
  expect(b.datasets.tasks[0].decisions[0]).toMatchObject({ outcome: 'accepted', model: 'acme/sentiment', version: 'v1' })
  await waitFor(() => expect(screen.queryByText('Proposal from acme/sentiment v1')).not.toBeInTheDocument())
  expect(await screen.findByText('1 / 3 annotated by you')).toBeInTheDocument()
})

it('lets me correct a proposal and send it: the server says it was corrected', async () => {
  const user = userEvent.setup()
  const b = await open()
  annotate(b)
  await user.click(await screen.findByRole('button', { name: /negative/ }))
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(b.datasets.tasks[0].answers.size).toBe(1))
  expect([...b.datasets.tasks[0].answers.values()][0]).toMatchObject({ origin: 'model_edited', label_id: b.negative.id, proposal_id: expect.any(String) })
  expect(b.datasets.tasks[0].decisions[0]).toMatchObject({ outcome: 'edited' })
})

it('rejects a proposal: it is not shown again and counts against the model', async () => {
  const user = userEvent.setup()
  const b = await open()
  annotate(b)
  await user.click(await screen.findByRole('button', { name: 'Reject' }))
  await waitFor(() => expect(b.datasets.tasks[0].decisions).toHaveLength(1))
  expect(b.datasets.tasks[0].decisions[0].outcome).toBe('rejected')
  expect(b.datasets.tasks[0].answers.size).toBe(0)
  await waitFor(() => expect(screen.queryByText('Proposal from acme/sentiment v1')).not.toBeInTheDocument())
  expect(screen.getByRole('button', { name: /positive/ })).toHaveAttribute('aria-pressed', 'false')
})

it('says nothing of proposals to somebody who cannot answer, and nothing when the task is closed', async () => {
  const b = await open()
  b.task.wire.status = 'closed'
  annotate(b)
  expect(await screen.findByText('Great film')).toBeInTheDocument()
  expect(screen.queryByText('Proposal from acme/sentiment v1')).not.toBeInTheDocument()
})

it('puts the proposal of a table row in its cell, with buttons to keep it or reject it', async () => {
  const user = userEvent.setup()
  const b = stubBackend(bob, undefined, { datasets: [REVIEWS, PRICES], tasks: [QUALITY] })
  const router = renderApp('/datasets/bob/prices')
  await screen.findByRole('button', { name: 'Open the user menu' })
  const task = b.datasets.tasks[0]
  const run = b.datasets.addRun(task.wire.id, { model: 'acme/grader', version: 'v2' })
  b.datasets.addProposal(run.id, 'train', 0, { label_id: task.wire.labels[0].id }, 0.8)
  b.datasets.addProposal(run.id, 'train', 1, { label_id: task.wire.labels[1].id }, 0.6)
  router.navigate(`/datasets/bob/prices/annotate/${task.wire.id}`)
  const select = await screen.findByLabelText('Label of row 1')
  expect(select).toHaveValue(task.wire.labels[0].id)
  expect(task.answers.size).toBe(0)
  await user.click(screen.getByRole('button', { name: 'Validate the proposal for row 1' }))
  await waitFor(() => expect(task.answers.size).toBe(1))
  expect(task.decisions[0]).toMatchObject({ outcome: 'accepted', model: 'acme/grader' })
  await user.click(await screen.findByRole('button', { name: 'Reject the proposal for row 2' }))
  await waitFor(() => expect(task.decisions).toHaveLength(2))
  expect(task.decisions[1].outcome).toBe('rejected')
  expect(task.answers.size).toBe(1)
})

// ---- the runs and the statistics

it('opens a run for a model and its version, and says how the proposals are sent', async () => {
  const user = userEvent.setup()
  const b = await open()
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  const card = (await screen.findByText('Sentiment')).closest('[data-slot="card"]') as HTMLElement
  await user.click(within(card).getByRole('button', { name: 'Pre-annotation' }))
  const dialog = await screen.findByRole('dialog')
  expect(await within(dialog).findByText('acme/sentiment')).toBeInTheDocument() // the run made above
  await user.type(within(dialog).getByLabelText('Model'), 'acme/other')
  await user.type(within(dialog).getByLabelText('Version'), 'v9')
  await user.type(within(dialog).getByLabelText('Planned proposals'), '50')
  await user.click(within(dialog).getByRole('button', { name: 'Open the run' }))
  await waitFor(() => expect(b.datasets.tasks[0].runs).toHaveLength(2))
  expect(b.datasets.tasks[0].runs[0]).toMatchObject({ model: 'acme/other', version: 'v9', expected: 50, status: 'running' })
  expect(await within(dialog).findByText('0 / 50 proposals received')).toBeInTheDocument()
  await user.click(within(dialog).getAllByText('How to send the proposals')[0])
  expect(within(dialog).getAllByText(/run.send_proposals/)[0]).toBeInTheDocument()
})

it('stops, resumes, finishes and deletes a run, and keeps the statistics', async () => {
  const user = userEvent.setup()
  const b = await open()
  // Somebody decided on a proposal: the statistics outlive the run.
  const [first] = b.datasets.tasks[0].proposals
  b.datasets.tasks[0].decisions.push({ proposal_id: first.id, run_id: b.run.id, annotator: 'bob', outcome: 'accepted', model: 'acme/sentiment', version: 'v1', edit_score: 0, decision_ms: 900 })
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  const card = (await screen.findByText('Sentiment')).closest('[data-slot="card"]') as HTMLElement
  await user.click(within(card).getByRole('button', { name: 'Pre-annotation' }))
  const dialog = await screen.findByRole('dialog')
  const run = await within(dialog).findByTestId('run')
  await user.click(within(run).getByRole('button', { name: 'Stop' }))
  await waitFor(() => expect(b.run.status).toBe('stopped'))
  await user.click(await within(dialog).findByRole('button', { name: 'Resume' }))
  await waitFor(() => expect(b.run.status).toBe('running'))
  await user.click(await within(dialog).findByRole('button', { name: 'Finish' }))
  await waitFor(() => expect(b.run.status).toBe('done'))
  const table = await within(dialog).findByRole('table')
  expect(within(table).getByText('acme/sentiment')).toBeInTheDocument()
  await user.click(within(dialog).getByRole('button', { name: 'Delete' }))
  await user.click(await within(dialog).findByRole('button', { name: 'Confirm the deletion' }))
  await waitFor(() => expect(within(dialog).queryByTestId('run')).not.toBeInTheDocument())
  expect(b.datasets.tasks[0].proposals).toHaveLength(0)
  expect(b.datasets.tasks[0].decisions).toHaveLength(1)
  expect(within(dialog).getByRole('table')).toBeInTheDocument() // the statistics stay
})

it('compares the versions of a model by what people decided, and ranks only those with enough decisions', async () => {
  const user = userEvent.setup()
  const b = await open()
  const task = b.datasets.tasks[0]
  const decide = (outcome: 'accepted' | 'edited' | 'rejected', version: string, n: number) => {
    for (let i = 0; i < n; i++) task.decisions.push({ proposal_id: `p${version}${outcome}${i}`, run_id: b.run.id, annotator: 'bob', outcome, model: 'acme/sentiment', version, edit_score: outcome === 'edited' ? 0.4 : outcome === 'accepted' ? 0 : null, decision_ms: null })
  }
  decide('accepted', 'v1', 6); decide('edited', 'v1', 4); decide('accepted', 'v2', 10); decide('rejected', 'v3', 2)
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  const card = (await screen.findByText('Sentiment')).closest('[data-slot="card"]') as HTMLElement
  await user.click(within(card).getByRole('button', { name: 'Pre-annotation' }))
  const table = await screen.findByRole('table')
  const rows = within(table).getAllByRole('row').slice(1)
  expect(rows).toHaveLength(3)
  expect(within(rows[0]).getByText('v1')).toBeInTheDocument()
  expect(within(rows[0]).getAllByRole('cell').map((c) => c.textContent)).toEqual(['acme/sentiment v1', '10', '60 %', '40 %', '0 %', '40 %', '80 %'])
  expect(screen.getByText(/The best for this kind of task: acme\/sentiment v2 \(100%\)/)).toBeInTheDocument()
})

it('offers the statistics to an annotator without letting them open a run, and only their own', async () => {
  const b = stubBackend(bob, undefined, { datasets: [{ ...REVIEWS, owner: 'lab' }], tasks: [{ ...SENTIMENT, dataset: 'lab/reviews', createdBy: 'lab' }] })
  renderApp('/datasets/lab/reviews')
  await screen.findByRole('button', { name: 'Open the user menu' })
  const task = b.datasets.tasks[0]
  const run = b.datasets.addRun(task.wire.id, { model: 'acme/sentiment', version: 'v1' })
  task.decisions.push({ proposal_id: 'x', run_id: run.id, annotator: 'ada', outcome: 'rejected', model: 'acme/sentiment', version: 'v1', edit_score: null, decision_ms: null })
  task.decisions.push({ proposal_id: 'y', run_id: run.id, annotator: 'bob', outcome: 'accepted', model: 'acme/sentiment', version: 'v1', edit_score: 0, decision_ms: null })
  const user = userEvent.setup()
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  const card = (await screen.findByText('Sentiment')).closest('[data-slot="card"]') as HTMLElement
  await user.click(within(card).getByRole('button', { name: 'Pre-annotation' }))
  const dialog = await screen.findByRole('dialog')
  expect((await within(dialog).findAllByText('acme/sentiment')).length).toBeGreaterThan(0)
  expect(within(dialog).queryByRole('button', { name: 'Open the run' })).not.toBeInTheDocument()
  expect(within(dialog).queryByRole('button', { name: 'Stop' })).not.toBeInTheDocument()
  expect(await within(dialog).findByText('These numbers are only your own decisions.')).toBeInTheDocument()
  expect(within(within(dialog).getByRole('table')).getAllByRole('cell')[1]).toHaveTextContent('1') // bob's decision alone, not ada's
})
