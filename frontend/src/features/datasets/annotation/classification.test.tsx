import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset, SeedTask } from '@/test/fakeDatasetsApi'
import { ada, bob, renderApp, Reply, stubBackend } from '@/test/render'

const REVIEWS: SeedDataset = {
  owner: 'bob', name: 'reviews', description: 'Movie reviews.', downloads: 40, tags: ['cinema'], columns: ['text', 'label'],
  splits: { train: [['Great film', 'p'], ['Bad film', 'n'], ['So-so film', 'm']], test: [['Held-out film', 'p']] },
}
const SHARED: SeedDataset = { owner: 'lab', name: 'shared', description: 'Open to everyone.', downloads: 10, columns: ['text', 'label'] }
const SECRET: SeedDataset = { owner: 'lab', name: 'secret', visibility: 'private', description: 'Not for you.' }
const SENTIMENT: SeedTask = { dataset: 'bob/reviews', name: 'Sentiment', labels: ['positive', 'negative', 'neutral'], createdBy: 'bob' }
const LAB_TASK: SeedTask = { dataset: 'lab/shared', name: 'Quality', labels: ['good', 'bad'], createdBy: 'lab' }

async function open(path: string, tasks: SeedTask[] = [SENTIMENT, LAB_TASK], user: typeof bob | typeof ada = bob) {
  const backend = stubBackend(user, undefined, { datasets: [REVIEWS, SHARED, SECRET], tasks })
  const router = renderApp(path)
  await screen.findByRole('button', { name: 'Open the user menu' })
  return { ...backend, router }
}

const taskId = (backend: Awaited<ReturnType<typeof open>>, name: string) => backend.datasets.tasks.find((t) => t.wire.name === name)!.wire.id

// ---- the list and the page of a dataset

it('lists the datasets the person can see, as the API gives them', async () => {
  await open('/datasets')
  expect(await screen.findByRole('link', { name: /bob\/reviews/ })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /lab\/shared/ })).toBeInTheDocument()
  expect(screen.queryByText('lab/secret')).not.toBeInTheDocument() // private, and not theirs
  expect(await screen.findByText('2 datasets')).toBeInTheDocument()
})

it('asks the server to search, and says so when nothing matches', async () => {
  const user = userEvent.setup()
  await open('/datasets')
  await screen.findByRole('link', { name: /bob\/reviews/ })
  await user.type(screen.getByRole('textbox', { name: 'Search datasets…' }), 'everyone')
  expect(await screen.findByRole('link', { name: /lab\/shared/ })).toBeInTheDocument()
  await waitFor(() => expect(screen.queryByRole('link', { name: /bob\/reviews/ })).not.toBeInTheDocument())
  await user.clear(screen.getByRole('textbox', { name: 'Search datasets…' }))
  await user.type(screen.getByRole('textbox', { name: 'Search datasets…' }), 'zzzz')
  expect(await screen.findByText('No dataset matches your search.')).toBeInTheDocument()
})

it('shows the first rows of the dataset in its preview, and its splits as files', async () => {
  const user = userEvent.setup()
  await open('/datasets/bob/reviews')
  await user.click(await screen.findByRole('tab', { name: 'Preview' }))
  expect(await screen.findByText('Great film')).toBeInTheDocument()
  await user.click(screen.getByRole('tab', { name: 'Files' }))
  expect(await screen.findByText('data/train')).toBeInTheDocument()
  expect(screen.getByText(/^3 rows/)).toBeInTheDocument()
})

it('does not show a private dataset that is not theirs', async () => {
  await open('/datasets/lab/secret')
  expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
})

// ---- the tasks of a dataset

it('lists the tasks of the dataset with my progress, and lets the people who can edit it make one', async () => {
  const user = userEvent.setup()
  await open('/datasets/bob/reviews')
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  expect(await screen.findByText('Sentiment')).toBeInTheDocument()
  expect(screen.getByText('You: 0 / 4')).toBeInTheDocument()
  expect(screen.getByText('negative')).toBeInTheDocument()
  expect(screen.queryByText('Quality')).not.toBeInTheDocument() // the task of another dataset
  expect(screen.getByRole('button', { name: /New task|Create a task|New annotation/i })).toBeInTheDocument()
})

it('does not offer to make a task to someone who cannot edit the dataset', async () => {
  const user = userEvent.setup()
  await open('/datasets/lab/shared')
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  expect(await screen.findByText('Quality')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /New task|Create a task|New annotation/i })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Annotate' })).toBeInTheDocument() // but anyone can annotate
})

it('opens the task from its name as well as from its button, so the card is the way in', async () => {
  const user = userEvent.setup()
  await open('/datasets/lab/shared')
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  const title = await screen.findByRole('link', { name: 'Quality' })
  expect(title.getAttribute('href')).toBe(screen.getByRole('link', { name: 'Annotate' }).getAttribute('href'))
  expect(title.getAttribute('href')).toMatch(/^\/datasets\/lab\/shared\/annotate\/.+/)
})

it('makes a task with its labels, in the column of the text', async () => {
  const user = userEvent.setup()
  const backend = await open('/datasets/bob/reviews', [])
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  expect(await screen.findByText(/No annotation task|nothing here|no task/i)).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  await user.type(within(dialog).getByLabelText('Name'), 'Mood')
  for (const label of ['joy', 'anger']) {
    await user.click(within(dialog).getByRole('button', { name: 'Add a label' }))
    const inner = (await screen.findAllByRole('dialog')).at(-1)!
    await user.type(within(inner).getByLabelText('Label name'), label)
    await user.click(within(inner).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.getAllByRole('dialog')).toHaveLength(1))
  }
  await user.click(within(dialog).getByRole('button', { name: 'Create' }))
  expect(await screen.findByText('Mood')).toBeInTheDocument()
  const made = backend.datasets.tasks[0].wire
  expect(made.config).toEqual({ text_column: 'text' })
  expect(made.labels.map((l) => l.name)).toEqual(['joy', 'anger'])
})

it('says so when the column of the text is not one of the dataset', async () => {
  const backend = await open('/datasets/bob/reviews', [])
  backend.datasets.intercept = (url, init) => (init?.method === 'POST' && url.endsWith('/tasks') ? new Reply(422, { detail: "The dataset has no column 'text'" }) : undefined)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  await user.type(within(dialog).getByLabelText('Name'), 'Mood')
  for (const label of ['joy', 'anger']) {
    await user.click(within(dialog).getByRole('button', { name: 'Add a label' }))
    const inner = (await screen.findAllByRole('dialog')).at(-1)!
    await user.type(within(inner).getByLabelText('Label name'), label)
    await user.click(within(inner).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.getAllByRole('dialog')).toHaveLength(1))
  }
  await user.click(within(dialog).getByRole('button', { name: 'Create' }))
  expect(await within(dialog).findByRole('alert')).toBeInTheDocument()
})

// ---- annotating

it('reads one row at a time, saves my answer, goes to the next row and counts my progress', async () => {
  const user = userEvent.setup()
  const backend = await open('/datasets/bob/reviews')
  const id = taskId(backend, 'Sentiment')
  backend.router.navigate(`/datasets/bob/reviews/annotate/${id}`)
  expect(await screen.findByText('Great film')).toBeInTheDocument()
  expect(screen.getByText('Row 1 of 3')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled() // nothing chosen yet
  await user.click(screen.getByRole('button', { name: /positive/ }))
  await user.type(screen.getByLabelText(/Why\?/), 'Praises it')
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  expect(await screen.findByText('Bad film')).toBeInTheDocument()
  expect(await screen.findByText('1 / 4 annotated by you')).toBeInTheDocument()
  const stored = [...backend.datasets.tasks[0].answers.values()]
  expect(stored).toHaveLength(1)
  expect(stored[0]).toMatchObject({ split: 'train', row_index: 0, reason: 'Praises it', status: 'submitted' })
  expect(stored[0].label_id).toBe(backend.datasets.tasks[0].wire.labels[0].id)
})

it('uses the keys of the labels and Enter, and gives my answer back when I come to the row again', async () => {
  const user = userEvent.setup()
  const backend = await open('/datasets/bob/reviews')
  backend.router.navigate(`/datasets/bob/reviews/annotate/${taskId(backend, 'Sentiment')}`)
  await screen.findByText('Great film')
  await user.keyboard('2')
  expect(screen.getByRole('button', { name: /negative/ })).toHaveAttribute('aria-pressed', 'true')
  await user.keyboard('{Enter}')
  await screen.findByText('Bad film')
  await user.click(screen.getByRole('button', { name: 'Previous' }))
  expect(await screen.findByText('Great film')).toBeInTheDocument()
  expect(screen.getByText('Answered')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /negative/ })).toHaveAttribute('aria-pressed', 'true')
})

it('goes to any row, and to another split', async () => {
  const user = userEvent.setup()
  const backend = await open('/datasets/bob/reviews')
  backend.router.navigate(`/datasets/bob/reviews/annotate/${taskId(backend, 'Sentiment')}`)
  await screen.findByText('Great film')
  await user.type(screen.getByLabelText('Go to row'), '3')
  await user.click(screen.getByRole('button', { name: 'Go' }))
  expect(await screen.findByText('So-so film')).toBeInTheDocument()
  expect(screen.getByText('Row 3 of 3')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'test' }))
  expect(await screen.findByText('Held-out film')).toBeInTheDocument()
  expect(screen.getByText('Row 1 of 1')).toBeInTheDocument()
})

it('removes my answer', async () => {
  const user = userEvent.setup()
  const backend = await open('/datasets/bob/reviews')
  backend.router.navigate(`/datasets/bob/reviews/annotate/${taskId(backend, 'Sentiment')}`)
  await screen.findByText('Great film')
  await user.click(screen.getByRole('button', { name: /positive/ }))
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await screen.findByText('Bad film')
  await user.click(screen.getByRole('button', { name: 'Previous' }))
  await user.click(await screen.findByRole('button', { name: 'Remove my answer' }))
  await waitFor(() => expect(backend.datasets.tasks[0].answers.size).toBe(0))
  expect(await screen.findByText('0 / 4 annotated by you')).toBeInTheDocument()
})

it('does not let anyone answer a task that is closed', async () => {
  const backend = await open('/datasets/bob/reviews', [{ ...SENTIMENT, status: 'closed' }])
  backend.router.navigate(`/datasets/bob/reviews/annotate/${taskId(backend, 'Sentiment')}`)
  expect(await screen.findByText('Great film')).toBeInTheDocument()
  expect(screen.getAllByText('Closed').length).toBeGreaterThan(0)
  expect(screen.getByRole('button', { name: /positive/ })).toBeDisabled()
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled()
})

it('says a task does not exist when it does not', async () => {
  const backend = await open('/datasets/bob/reviews')
  backend.router.navigate('/datasets/bob/reviews/annotate/00000000-0000-4000-8000-ffffffffffff')
  expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
})

// ---- changing a task

it('renames a task, closes it and changes its labels, the answers keeping theirs', async () => {
  const user = userEvent.setup()
  const backend = await open('/datasets/bob/reviews')
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: 'Edit' }))
  const dialog = await screen.findByRole('dialog')
  const name = within(dialog).getByLabelText('Name')
  await user.clear(name)
  await user.type(name, 'Feeling')
  await user.click(within(dialog).getByRole('button', { name: 'Close the task' }))
  await user.click(within(dialog).getAllByRole('button', { name: 'Delete this label' })[2]) // neutral
  await user.click(within(dialog).getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('Feeling')).toBeInTheDocument()
  const task = backend.datasets.tasks[0].wire
  expect(task).toMatchObject({ name: 'Feeling', status: 'closed' })
  expect(task.labels.map((l) => l.name)).toEqual(['positive', 'negative'])
  expect(screen.getByText('Closed')).toBeInTheDocument()
})
