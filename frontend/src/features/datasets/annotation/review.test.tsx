import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it } from 'vitest'
import type { SeedDataset, SeedTask } from '@/test/fakeDatasetsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

const REVIEWS: SeedDataset = {
  owner: 'bob', name: 'reviews', description: 'Movie reviews.', columns: ['text', 'label'],
  splits: { train: [['Great film', 'p'], ['Bad film', 'n'], ['So-so film', 'm'], ['No proposal here', 'x']] },
}
const SENTIMENT: SeedTask = { dataset: 'bob/reviews', name: 'Sentiment', labels: ['positive', 'negative'], createdBy: 'bob' }

beforeEach(() => localStorage.clear())

async function open() {
  const backend = stubBackend(bob, undefined, { datasets: [REVIEWS], tasks: [SENTIMENT] })
  const router = renderApp('/datasets/bob/reviews')
  await screen.findByRole('button', { name: 'Open the user menu' })
  const task = backend.datasets.tasks.find((t) => t.wire.name === 'Sentiment')!
  const run = backend.datasets.addRun(task.wire.id, { model: 'acme/sentiment', version: 'v1' })
  const [positive] = task.wire.labels
  // Row 0 is sure to 0.9, row 1 to 0.3, row 2 to 0.6; row 3 has no proposal.
  for (const [row, confidence] of [[0, 0.9], [1, 0.3], [2, 0.6]] as const) backend.datasets.addProposal(run.id, 'train', row, { label_id: positive.id }, confidence)
  router.navigate(`/datasets/bob/reviews/annotate/${task.wire.id}`)
  return { ...backend, router, task, run }
}

it('hides the proposals that are less sure than the threshold, and remembers it', async () => {
  const user = userEvent.setup()
  const b = await open()
  expect(await screen.findByText('Great film')).toBeInTheDocument()
  const controls = await screen.findByRole('group', { name: 'Proposals to review' })
  await user.selectOptions(within(controls).getByLabelText('Show proposals'), '0.6')
  expect(await screen.findByText('Proposal from acme/sentiment v1')).toBeInTheDocument() // 90% on row 0
  await user.click(screen.getByRole('button', { name: 'Next' }))
  expect(await screen.findByText('Bad film')).toBeInTheDocument()
  expect(screen.queryByText('Proposal from acme/sentiment v1')).not.toBeInTheDocument() // 30%: hidden
  expect(localStorage.getItem(`myhug.review.${b.task.wire.id}`)).toContain('0.6')
})

it('reviews the rows that have a proposal from the least sure, and tells how many are left', async () => {
  const user = userEvent.setup()
  const b = await open()
  const controls = await screen.findByRole('group', { name: 'Proposals to review' })
  await user.selectOptions(within(controls).getByLabelText('Order'), 'confidence_asc')
  expect(await screen.findByText('Bad film')).toBeInTheDocument() // 30% first
  expect(screen.getByText('30% confident')).toBeInTheDocument()
  expect(screen.getByText('3 left to decide')).toBeInTheDocument()
  expect(screen.getByText('Row 1 of 3')).toBeInTheDocument() // the row without a proposal is not in the review
  await user.click(screen.getByRole('button', { name: 'Validate as it is' }))
  await waitFor(() => expect(b.datasets.tasks[0].answers.size).toBe(1))
  expect(await screen.findByText('2 left to decide')).toBeInTheDocument()
  expect(screen.getByText('Bad film')).toBeInTheDocument() // the answered row stays where it was
  await user.click(screen.getByRole('button', { name: 'Next' }))
  expect(await screen.findByText('So-so film')).toBeInTheDocument() // then 60%
  expect(localStorage.getItem(`myhug.review.${b.task.wire.id}`)).toContain('confidence_asc')
})

it('tells how a model does by band of confidence', async () => {
  const user = userEvent.setup()
  const b = await open()
  const [first, second] = b.datasets.tasks[0].proposals
  b.datasets.tasks[0].decisions.push(
    { proposal_id: first.id, run_id: b.run.id, annotator: 'bob', confidence: 0.9, outcome: 'accepted', model: 'acme/sentiment', version: 'v1', edit_score: 0, decision_ms: 900 },
    { proposal_id: second.id, run_id: b.run.id, annotator: 'bob', confidence: 0.3, outcome: 'rejected', model: 'acme/sentiment', version: 'v1', edit_score: null, decision_ms: 900 },
  )
  b.router.navigate('/datasets/bob/reviews')
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  const card = (await screen.findByText('Sentiment')).closest('[data-slot="card"]') as HTMLElement
  await user.click(within(card).getByRole('button', { name: 'Pre-annotation' }))
  const dialog = await screen.findByRole('dialog')
  expect(await within(dialog).findByText('acme/sentiment v1, 80–100%: 1 decided, 100% kept as they were')).toBeInTheDocument()
  expect(within(dialog).getByText('acme/sentiment v1, 20–40%: 1 decided, 0% kept as they were')).toBeInTheDocument()
})
