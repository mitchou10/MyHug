import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset, SeedTask } from '@/test/fakeDatasetsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

const REVIEWS: SeedDataset = {
  owner: 'bob', name: 'reviews', description: 'Movie reviews.', columns: ['text', 'label'],
  splits: { train: [['Great film', 'p'], ['Bad film', 'n']] },
}
const SHARED: SeedDataset = { owner: 'lab', name: 'shared', description: 'Open.', columns: ['text', 'label'], splits: { train: [['One', 'a']] } }
const SECRET: SeedDataset = { owner: 'lab', name: 'secret', visibility: 'private', description: 'Not for you.' }

const SENTIMENT: SeedTask = { dataset: 'bob/reviews', name: 'Sentiment', labels: ['positive', 'negative'], createdBy: 'bob' }
const QUALITY: SeedTask = { dataset: 'lab/shared', name: 'Quality', labels: ['good', 'bad'], createdBy: 'lab' }
const OLD: SeedTask = { dataset: 'lab/shared', name: 'Old survey', labels: ['x'], createdBy: 'lab', status: 'closed' }
const HIDDEN: SeedTask = { dataset: 'lab/secret', name: 'Hidden task', labels: ['x'], createdBy: 'lab' }
const BOXES: SeedTask = { dataset: 'bob/reviews', name: 'Boxes', type: 'image_detection', labels: ['car'], createdBy: 'bob' }

async function open(path = '/annotations') {
  const backend = stubBackend(bob, undefined, { datasets: [REVIEWS, SHARED, SECRET], tasks: [SENTIMENT, QUALITY, OLD, HIDDEN, BOXES] })
  const router = renderApp(path)
  await screen.findByRole('button', { name: 'Open the user menu' })
  return { ...backend, router }
}

/** Answers a row of a task the way the annotation space does: it submits a label. */
async function answer(backend: Awaited<ReturnType<typeof open>>, name: string, rowIndex: number) {
  const task = backend.datasets.tasks.find((t) => t.wire.name === name)!
  const response = await fetch(`/api/tasks/${task.wire.id}/rows/train/${rowIndex}/annotation`, { method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ label_id: task.wire.labels[0].id, status: 'submitted' }) })
  expect(response.ok).toBe(true)
}

it('has an entry in the sidebar, under the datasets, that opens the page', async () => {
  const user = userEvent.setup()
  await open('/datasets')
  const nav = screen.getByRole('link', { name: 'Annotations' })
  expect(screen.getByRole('link', { name: 'Datasets' }).compareDocumentPosition(nav) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  await user.click(nav)
  expect(await screen.findByRole('heading', { name: 'Annotations' })).toBeInTheDocument()
  expect(await screen.findByText('Sentiment')).toBeInTheDocument()
})

it('lists the tasks of every dataset the person can see, with their dataset and their type', async () => {
  await open()
  expect(await screen.findByRole('link', { name: 'Sentiment' })).toHaveAttribute('href', expect.stringMatching(/^\/datasets\/bob\/reviews\/annotate\/.+/))
  expect(screen.getByRole('link', { name: 'Quality' })).toBeInTheDocument() // the dataset of somebody else
  expect(screen.queryByText('Hidden task')).not.toBeInTheDocument() // the dataset is private, and not theirs
  expect(screen.getAllByRole('link', { name: 'bob/reviews' }).length).toBeGreaterThan(0)
})

it('says where the person stands on each task, and filters by it', async () => {
  const user = userEvent.setup()
  const backend = await open()
  await screen.findByText('Sentiment')
  await answer(backend, 'Sentiment', 0) // 1 of 2 rows
  await answer(backend, 'Quality', 0) // 1 of 1 row
  await user.click(screen.getByRole('button', { name: 'All' })) // asks again

  await user.click(screen.getByRole('button', { name: 'Done' }))
  await waitFor(() => expect(screen.queryByText('Sentiment')).not.toBeInTheDocument())
  expect(screen.getByText('Quality')).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'In progress' }))
  expect(await screen.findByText('Sentiment')).toBeInTheDocument()
  expect(screen.queryByText('Quality')).not.toBeInTheDocument()
  expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '1')
  expect(screen.getByText('1 / 2 rows done')).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Closed' }))
  expect(await screen.findByText('Old survey')).toBeInTheDocument()
  expect(screen.queryByText('Sentiment')).not.toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'To do' }))
  expect(await screen.findByText('Boxes')).toBeInTheDocument()
  expect(screen.queryByText('Old survey')).not.toBeInTheDocument()
})

it('searches, filters by kind of task and by the tasks I made, and says so when nothing matches', async () => {
  const user = userEvent.setup()
  await open()
  await screen.findByText('Sentiment')

  await user.type(screen.getByRole('textbox', { name: 'Search tasks…' }), 'quality')
  await waitFor(() => expect(screen.queryByText('Sentiment')).not.toBeInTheDocument())
  expect(screen.getByText('Quality')).toBeInTheDocument()
  await user.clear(screen.getByRole('textbox', { name: 'Search tasks…' }))

  await user.selectOptions(screen.getByRole('combobox', { name: 'Type of task' }), 'image_detection')
  expect(await screen.findByText('Boxes')).toBeInTheDocument()
  await waitFor(() => expect(screen.queryByText('Sentiment')).not.toBeInTheDocument())
  await user.selectOptions(screen.getByRole('combobox', { name: 'Type of task' }), '')

  await user.click(screen.getByRole('button', { name: 'Made by me' }))
  await waitFor(() => expect(screen.queryByText('Quality')).not.toBeInTheDocument()) // made by lab
  expect(screen.getByText('Sentiment')).toBeInTheDocument()

  await user.type(screen.getByRole('textbox', { name: 'Search tasks…' }), 'zzz')
  expect(await screen.findByText('No task matches.')).toBeInTheDocument()
  expect(within(document.body).queryByRole('progressbar')).not.toBeInTheDocument()
})

// ---- a new annotation, step by step

it('makes a task step by step: the dataset, then what to ask, then how, and opens it', async () => {
  const user = userEvent.setup()
  const backend = await open()
  await user.click(await screen.findByRole('button', { name: 'New annotation' }))
  const dialog = await screen.findByRole('dialog')
  expect(within(dialog).getByRole('listitem', { current: 'step' })).toHaveTextContent('Dataset')
  expect(within(dialog).getByRole('button', { name: 'Next' })).toBeDisabled()

  await user.click(await within(dialog).findByRole('button', { name: /bob\/reviews/ }))
  await user.click(within(dialog).getByRole('button', { name: 'Next' }))
  expect(await within(dialog).findByRole('button', { name: /Entity extraction/ })).toBeInTheDocument()
  expect(within(dialog).getByRole('listitem', { current: 'step' })).toHaveTextContent('Task')
  await user.click(within(dialog).getByRole('button', { name: 'Next' }))

  expect(within(dialog).getByRole('listitem', { current: 'step' })).toHaveTextContent('Settings')
  expect(within(dialog).getByRole('button', { name: 'Create' })).toBeDisabled()
  await user.type(within(dialog).getByLabelText('Name'), 'Mood')
  for (const label of ['joy', 'anger']) {
    await user.click(within(dialog).getByRole('button', { name: 'Add a label' }))
    const inner = (await screen.findAllByRole('dialog')).at(-1)!
    await user.type(within(inner).getByLabelText('Label name'), label)
    await user.click(within(inner).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.getAllByRole('dialog')).toHaveLength(1))
  }
  await user.click(within(dialog).getByRole('button', { name: 'Create' }))
  await waitFor(() => expect(backend.datasets.tasks.some((t) => t.wire.name === 'Mood')).toBe(true))
  const made = backend.datasets.tasks.find((t) => t.wire.name === 'Mood')!.wire
  expect(made.labels.map((l) => l.name)).toEqual(['joy', 'anger'])
  expect(backend.router.state.location.pathname).toBe(`/datasets/bob/reviews/annotate/${made.id}`)
})

it('keeps the person from going on with a dataset they cannot add a task to', async () => {
  const user = userEvent.setup()
  await open()
  await user.click(await screen.findByRole('button', { name: 'New annotation' }))
  const dialog = await screen.findByRole('dialog')
  await user.click(await within(dialog).findByRole('button', { name: /lab\/shared/ }))
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('You cannot add a task to this dataset')
  expect(within(dialog).getByRole('button', { name: 'Next' })).toBeDisabled()
})
