import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset, SeedTask } from '@/test/fakeDatasetsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

const ANSWERS: SeedDataset = {
  owner: 'bob', name: 'duels', description: 'Two answers to a question.', columns: ['question', 'base', 'tuned'],
  splits: { train: [['Why is the sky blue?', 'Because of the sea.', 'Light scatters in the air.'], ['What is 2 + 2?', 'Four.', 'Five.']] },
}
const JUDGE: SeedTask = { dataset: 'bob/duels', name: 'Judge', type: 'preference', promptColumn: 'question', outputColumns: ['base', 'tuned'], criteria: ['accurate', 'concise'], instruction: 'Pick the answer you would rather receive', createdBy: 'bob' }

async function open(path: string, tasks: SeedTask[] = [JUDGE]) {
  const backend = stubBackend(bob, undefined, { datasets: [ANSWERS], tasks })
  const router = renderApp(path)
  await screen.findByRole('button', { name: 'Open the user menu' })
  const task = (name: string) => backend.datasets.tasks.find((t) => t.wire.name === name)!
  return { ...backend, router, task, go: (name: string) => router.navigate(`/datasets/bob/duels/annotate/${task(name).wire.id}`) }
}

it('makes a task from a prompt column, two columns of outputs and criteria', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/duels', [])
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  await user.click(within(dialog).getByRole('button', { name: /Preference/ }))
  await user.type(within(dialog).getByLabelText('Name'), 'Judge')
  expect(within(dialog).queryByRole('button', { name: 'Add a label' })).not.toBeInTheDocument()
  await user.selectOptions(within(dialog).getByLabelText('Column of the prompt (optional)'), 'question')
  await user.selectOptions(within(dialog).getByLabelText('Column of the first output'), 'base')
  await user.selectOptions(within(dialog).getByLabelText('Column of the second output'), 'tuned')
  await user.type(within(dialog).getByLabelText('Criteria (optional)'), 'accurate, concise')
  await user.click(within(dialog).getByRole('button', { name: 'Create' }))
  await waitFor(() => expect(b.datasets.tasks).toHaveLength(1))
  expect(b.datasets.tasks[0].wire).toMatchObject({ type: 'preference', config: { prompt_column: 'question', output_columns: ['base', 'tuned'], criteria: ['accurate', 'concise'] } })
  expect(b.datasets.tasks[0].wire.labels.map((l) => l.name)).toEqual(['A', 'B', 'tie'])
})

it('does not let the same column be both outputs', async () => {
  const user = userEvent.setup()
  await open('/datasets/bob/duels', [])
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  await user.click(within(dialog).getByRole('button', { name: /Preference/ }))
  await user.type(within(dialog).getByLabelText('Name'), 'Judge')
  await user.selectOptions(within(dialog).getByLabelText('Column of the first output'), 'base')
  await user.selectOptions(within(dialog).getByLabelText('Column of the second output'), 'base')
  expect(within(dialog).getByRole('button', { name: 'Create' })).toBeDisabled()
})

it('shows the prompt and the two outputs, and sends the choice with its criteria', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/duels')
  b.go('Judge')
  expect(await screen.findByText('Why is the sky blue?')).toBeInTheDocument()
  expect(screen.getByText('Pick the answer you would rather receive')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled()
  // The first row shows `base` first (A), so the right-hand output is `tuned`.
  const [left, right] = screen.getAllByRole('button', { name: /Output [12]/ })
  expect(within(left).getByText('Because of the sea.')).toBeInTheDocument()
  expect(within(right).getByText('Light scatters in the air.')).toBeInTheDocument()
  await user.click(right)
  await user.click(screen.getByLabelText('accurate'))
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  expect(await screen.findByText('What is 2 + 2?')).toBeInTheDocument()
  const saved = [...b.task('Judge').answers.values()][0]
  const labelB = b.task('Judge').wire.labels.find((l) => l.name === 'B')!.id
  expect(saved).toMatchObject({ row_index: 0, label_id: labelB, criteria: ['accurate'], shown_first: 'A' })
})

it('shows the outputs in the other order when the row is shown the other way, and keeps the choice per output', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/duels')
  b.go('Judge')
  await screen.findByText('Why is the sky blue?')
  await user.click(screen.getByRole('button', { name: /Skip/ }))
  await screen.findByText('What is 2 + 2?')
  // The second row is shown `tuned` first: the left-hand output is B.
  const [left] = screen.getAllByRole('button', { name: /Output [12]/ })
  expect(within(left).getByText('Five.')).toBeInTheDocument()
  await user.click(left) // chooses B (`tuned`), not the output of the first column
  await user.keyboard('{Enter}')
  await waitFor(() => expect(b.task('Judge').answers.size).toBe(1))
  const labelB = b.task('Judge').wire.labels.find((l) => l.name === 'B')!.id
  expect([...b.task('Judge').answers.values()][0]).toMatchObject({ row_index: 1, label_id: labelB, shown_first: 'B' })
})

it('answers a tie with the key 3', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/duels')
  b.go('Judge')
  await screen.findByText('Why is the sky blue?')
  await user.keyboard('3{Enter}')
  await waitFor(() => expect(b.task('Judge').answers.size).toBe(1))
  const tie = b.task('Judge').wire.labels.find((l) => l.name === 'tie')!.id
  expect([...b.task('Judge').answers.values()][0].label_id).toBe(tie)
})

// ---- a model that judges the pairs

it('offers the preannotators that answer a preference, and no other', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/duels')
  b.datasets.addPreannotator({ owner: 'bob', name: 'judge', taskTypes: ['preference'], description: 'Prefers the longer answer' })
  b.datasets.addPreannotator({ owner: 'bob', name: 'mood', taskTypes: ['classification'] })
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  const card = (await screen.findByText('Judge')).closest('[data-slot="card"]') as HTMLElement
  await user.click(within(card).getByRole('button', { name: 'Pre-annotation' }))
  const dialog = await screen.findByRole('dialog')
  expect(await within(dialog).findByText('bob/judge')).toBeInTheDocument()
  expect(within(dialog).queryByText('bob/mood')).not.toBeInTheDocument()
})

it('starts the form from the choice of a model, in the order of the row, and keeps it when I validate it', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/duels')
  const task = b.task('Judge')
  const run = b.datasets.addRun(task.wire.id, { model: 'bob/judge', version: '1.0' })
  const labelB = task.wire.labels.find((l) => l.name === 'B')!.id
  b.datasets.addProposal(run.id, 'train', 0, { label_id: labelB }, 0.8)
  b.go('Judge')
  expect(await screen.findByText('Proposal from bob/judge 1.0')).toBeInTheDocument()
  // B is `tuned`, shown on the right of the first row: that is what the model chose.
  const [left, right] = screen.getAllByRole('button', { name: /Output [12]/ })
  expect(left).toHaveAttribute('aria-pressed', 'false')
  expect(right).toHaveAttribute('aria-pressed', 'true')
  expect(task.answers.size).toBe(0) // a proposal is not an answer
  await user.click(screen.getByRole('button', { name: 'Validate as it is' }))
  await waitFor(() => expect(task.answers.size).toBe(1))
  expect([...task.answers.values()][0]).toMatchObject({ origin: 'model_accepted', label_id: labelB })
})
