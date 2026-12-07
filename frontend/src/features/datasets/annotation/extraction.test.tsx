import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset } from '@/test/fakeDatasetsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

const REVIEWS: SeedDataset = {
  owner: 'bob', name: 'reviews', columns: ['text', 'label'],
  splits: { train: [['Great film', 'p'], ['Paid 12 euros', 'n'], ['So-so film', 'm']] },
}

async function open(path = '/datasets/bob/reviews') {
  const backend = stubBackend(bob, undefined, { datasets: [REVIEWS], tasks: [] })
  const router = renderApp(path)
  await screen.findByRole('button', { name: 'Open the user menu' })
  return { ...backend, router }
}

/** A task of the given kind, with the labels it needs, as the server would hold it. */
function made(backend: Awaited<ReturnType<typeof open>>, type: 'ner' | 'qa') {
  const wire = backend.datasets.addTask({ dataset: 'bob/reviews', name: type === 'ner' ? 'Entities' : 'Questions', type, labels: type === 'ner' ? ['thing', 'price'] : [], createdBy: 'bob' })
  Object.assign(wire.labels[1] ?? {}, { value_type: 'number', formats: ['D+'] })
  return wire
}

const stored = (backend: Awaited<ReturnType<typeof open>>) => [...backend.datasets.tasks[0].answers.values()]

// ---- making the tasks

it('makes a task of entities with one label, and one of questions with none', async () => {
  const user = userEvent.setup()
  const backend = await open()
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  await user.click(within(dialog).getByRole('button', { name: /Entity extraction/ }))
  await user.type(within(dialog).getByLabelText('Name'), 'People')
  expect(within(dialog).getByRole('button', { name: 'Create' })).toBeDisabled() // a label is needed
  await user.click(within(dialog).getByRole('button', { name: 'Add a label' }))
  const inner = (await screen.findAllByRole('dialog')).at(-1)!
  await user.type(within(inner).getByLabelText('Label name'), 'person')
  await user.click(within(inner).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.getAllByRole('dialog')).toHaveLength(1))
  await user.click(within(dialog).getByRole('button', { name: 'Create' }))
  expect(await screen.findByText('People')).toBeInTheDocument()
  expect(backend.datasets.tasks[0].wire).toMatchObject({ type: 'ner', labels: [{ name: 'person', kind: 'entity', value_type: 'text' }] })

  await user.click(screen.getByRole('button', { name: /New/ }))
  const second = await screen.findByRole('dialog')
  await user.click(within(second).getByRole('button', { name: /Question answering/ }))
  expect(within(second).queryByRole('button', { name: 'Add a label' })).not.toBeInTheDocument()
  await user.type(within(second).getByLabelText('Name'), 'Facts')
  await user.click(within(second).getByRole('button', { name: 'Create' }))
  expect(await screen.findByText('Facts')).toBeInTheDocument()
  expect(backend.datasets.tasks[1].wire).toMatchObject({ type: 'qa', labels: [] })
})

// ---- entities

it('marks passages with the keys of the labels and sends them in characters', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const id = made(backend, 'ner').id
  backend.router.navigate(`/datasets/bob/reviews/annotate/${id}`)
  expect(await screen.findByText('Great')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled() // no passage yet
  await user.click(screen.getByText('Great'))
  await user.keyboard('{Shift>}')
  await user.click(screen.getByText('film'))
  await user.keyboard('{/Shift}')
  await user.keyboard('1')
  const list = await screen.findByRole('list', { name: 'Passages' })
  expect(within(list).getByText('« Great film »')).toBeInTheDocument()
  await user.click(screen.getByText('Great'))
  await user.keyboard('1')
  await user.keyboard('{Enter}')
  expect(await screen.findByText('Paid')).toBeInTheDocument()
  const [answer] = stored(backend)
  const { id: thing } = backend.datasets.tasks[0].wire.labels[0]
  expect(answer.spans).toMatchObject([{ label_id: thing, start: 0, end: 5, text: 'Great' }, { label_id: thing, start: 0, end: 10, text: 'Great film' }])
})

it('takes a label away when it is chosen again for the same passage, and may give one passage two labels', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const id = made(backend, 'ner').id
  backend.router.navigate(`/datasets/bob/reviews/annotate/${id}`)
  await user.click(await screen.findByText('Great'))
  await user.keyboard('12')
  expect(within(await screen.findByRole('list', { name: 'Passages' })).getAllByRole('listitem')).toHaveLength(2)
  await user.keyboard('1')
  expect(within(screen.getByRole('list', { name: 'Passages' })).getAllByRole('listitem')).toHaveLength(1)
  await user.click(screen.getByRole('button', { name: 'Remove this passage' }))
  expect(screen.queryByRole('list', { name: 'Passages' })).not.toBeInTheDocument()
})

it('warns about a value that does not follow the format of its label, and still saves it', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const id = made(backend, 'ner').id
  backend.router.navigate(`/datasets/bob/reviews/annotate/${id}`)
  await user.click(await screen.findByRole('button', { name: 'Next' }))
  await user.click(await screen.findByText('12'))
  await user.keyboard('2')
  await user.type(await screen.findByLabelText('Normalized value'), 'twelve')
  expect(screen.getByText(/Does not match D\+/)).toBeInTheDocument()
  await user.clear(screen.getByLabelText('Normalized value'))
  await user.type(screen.getByLabelText('Normalized value'), '12')
  expect(screen.queryByText(/Does not match/)).not.toBeInTheDocument()
  await user.type(screen.getByLabelText('Normalized value'), 'x')
  expect(screen.getByText(/Does not match/)).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(stored(backend)).toHaveLength(1))
  expect(stored(backend)[0].spans[0]).toMatchObject({ value: '12x', text: '12', start: 5, end: 7 })
  expect(stored(backend)[0].warnings).toHaveLength(1) // the server kept it as written, and said so
})

it('gives my passages back when I come to the row again, and takes my answer away', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const id = made(backend, 'ner').id
  backend.router.navigate(`/datasets/bob/reviews/annotate/${id}`)
  await user.click(await screen.findByText('Great'))
  await user.keyboard('1{Enter}')
  expect(await screen.findByText('Paid')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Previous' }))
  expect(await screen.findByRole('list', { name: 'Passages' })).toHaveTextContent('« Great »')
  await user.click(screen.getByRole('button', { name: 'Remove my answer' }))
  await waitFor(() => expect(stored(backend)).toHaveLength(0))
  expect(screen.queryByRole('list', { name: 'Passages' })).not.toBeInTheDocument()
})

// ---- questions and answers

it('writes several questions with a typed answer, an answer taken from the text and its sources', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const id = made(backend, 'qa').id
  backend.router.navigate(`/datasets/bob/reviews/annotate/${id}`)
  expect(await screen.findByText('Great')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled() // a question needs its answer
  await user.type(screen.getByLabelText('Question 1'), 'What is great?')
  await user.click(screen.getByText('Great'))
  await user.click(within(await screen.findByRole('menu')).getByRole('menuitem', { name: /Answer of Q1/ }))
  expect(screen.getByLabelText('Answer 1')).toHaveValue('Great')
  await user.click(screen.getByText('film'))
  await user.keyboard('1') // the source of the active question
  expect(screen.getByText('« film »')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Add a question' }))
  await user.type(screen.getByLabelText('Question 2'), 'Verdict?')
  await user.type(screen.getByLabelText('Answer 2'), 'Positive')
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  expect(await screen.findByText('Paid')).toBeInTheDocument()
  expect(stored(backend)[0].pairs).toMatchObject([
    { question: 'What is great?', answer: 'Great', answer_span: { start: 0, end: 5 }, sources: [{ start: 6, end: 10, text: 'film' }] },
    { question: 'Verdict?', answer: 'Positive', answer_span: null, sources: [] },
  ])
})

it('does not let anyone answer a task of questions that is closed', async () => {
  const backend = await open()
  const wire = made(backend, 'qa')
  wire.status = 'closed'
  backend.router.navigate(`/datasets/bob/reviews/annotate/${wire.id}`)
  expect(await screen.findByLabelText('Question 1')).toBeDisabled()
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled()
})
