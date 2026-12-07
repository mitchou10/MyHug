import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset } from '@/test/fakeDatasetsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

const PRICES: SeedDataset = {
  owner: 'bob', name: 'prices', modality: 'tabular', columns: ['id', 'city', 'price'],
  splits: { train: [['h1', 'Paris', 300], ['h2', 'Lyon', 150], ['h3', 'Nice', 'n/a'], ['h4', 'Lille', 90]], test: [['h5', 'Brest', 210]] },
}

async function open(path = '/datasets/bob/prices') {
  const backend = stubBackend(bob, undefined, { datasets: [PRICES], tasks: [] })
  const router = renderApp(path)
  await screen.findByRole('button', { name: 'Open the user menu' })
  return { ...backend, router }
}

type Backend = Awaited<ReturnType<typeof open>>
const regression = (b: Backend) => b.datasets.addTask({ dataset: 'bob/prices', name: 'Value', type: 'regression', scale: { min: 0, max: 500, step: 10, unit: '€' }, createdBy: 'bob' })
const grading = (b: Backend) => b.datasets.addTask({ dataset: 'bob/prices', name: 'Quality', type: 'row_label', labels: ['good', 'bad'], createdBy: 'bob' })
const stored = (b: Backend) => [...b.datasets.tasks[0].answers.values()]
const prices = () => screen.getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell')[3]?.textContent)
const cities = () => screen.getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell')[2].textContent)

// ---- making the tasks

it('makes a regression with its scale, without any text column', async () => {
  const user = userEvent.setup()
  const backend = await open()
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  await user.click(within(dialog).getByRole('button', { name: /Regression/ }))
  expect(within(dialog).queryByLabelText('Column of the text')).not.toBeInTheDocument()
  expect(within(dialog).queryByRole('button', { name: 'Add a label' })).not.toBeInTheDocument()
  await user.type(within(dialog).getByLabelText('Name'), 'Price')
  await user.clear(within(dialog).getByLabelText('Maximum'))
  await user.type(within(dialog).getByLabelText('Maximum'), '500')
  await user.type(within(dialog).getByLabelText('Unit'), '€')
  await user.click(within(dialog).getByRole('button', { name: 'Create' }))
  expect(await screen.findByText('Price')).toBeInTheDocument()
  expect(backend.datasets.tasks[0].wire).toMatchObject({ type: 'regression', labels: [], config: { min: 0, max: 500, unit: '€' } })
  expect(await screen.findByText('From 0 to 500 €')).toBeInTheDocument()
})

it('does not make a regression whose scale is not valid', async () => {
  const user = userEvent.setup()
  await open()
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  await user.click(within(dialog).getByRole('button', { name: /Regression/ }))
  await user.type(within(dialog).getByLabelText('Name'), 'Price')
  expect(within(dialog).getByRole('button', { name: 'Create' })).toBeEnabled()
  await user.clear(within(dialog).getByLabelText('Maximum'))
  await user.type(within(dialog).getByLabelText('Maximum'), '0')
  expect(within(dialog).getByRole('button', { name: 'Create' })).toBeDisabled()
})

it('offers the tasks on a table to a table only', async () => {
  const user = userEvent.setup()
  const backend = stubBackend(bob, undefined, { datasets: [{ owner: 'bob', name: 'notes', columns: ['text', 'label'] }], tasks: [] })
  renderApp('/datasets/bob/notes')
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  expect(within(dialog).queryByRole('button', { name: /Regression/ })).not.toBeInTheDocument()
  expect(within(dialog).queryByRole('button', { name: /Row labelling/ })).not.toBeInTheDocument()
  expect(backend.datasets.tasks).toHaveLength(0)
})

it('changes the scale of a regression', async () => {
  const user = userEvent.setup()
  const backend = await open()
  regression(backend)
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: /Edit/ }))
  const dialog = await screen.findByRole('dialog')
  expect(within(dialog).queryByRole('button', { name: 'Add a label' })).not.toBeInTheDocument()
  await user.clear(within(dialog).getByLabelText('Maximum'))
  await user.type(within(dialog).getByLabelText('Maximum'), '1000')
  await user.click(within(dialog).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(backend.datasets.tasks[0].wire.config).toMatchObject({ min: 0, max: 1000 }))
})

// ---- annotating a table

it('shows the cells of the rows and lets me label a row, then take the label back', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const task = grading(backend)
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  expect(await screen.findByText('Paris')).toBeInTheDocument()
  expect(screen.getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['#', 'id', 'city', 'price', 'My answer'])
  await user.selectOptions(screen.getByLabelText('Label of row 2'), 'bad')
  await waitFor(() => expect(stored(backend)).toHaveLength(1))
  expect(stored(backend)[0]).toMatchObject({ split: 'train', row_index: 1, label_id: task.labels[1].id })
  expect(await screen.findByText('1 / 5 annotated by you')).toBeInTheDocument()
  await user.selectOptions(screen.getByLabelText('Label of row 2'), '')
  await waitFor(() => expect(stored(backend)).toHaveLength(0))
})

it('saves the number of a regression when the field is left, and takes it back when it is emptied', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const task = regression(backend)
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  await user.type(await screen.findByLabelText('Value of row 1'), '120')
  expect(stored(backend)).toHaveLength(0) // not before the field is left
  await user.keyboard('{Enter}')
  await waitFor(() => expect(stored(backend)).toHaveLength(1))
  expect(stored(backend)[0]).toMatchObject({ row_index: 0, value: 120, status: 'submitted' })
  await user.clear(screen.getByLabelText('Value of row 1'))
  await user.tab()
  await waitFor(() => expect(stored(backend)).toHaveLength(0))
})

it('tells when a number is outside of the scale and does not keep it', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const task = regression(backend)
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  await user.type(await screen.findByLabelText('Value of row 1'), '900{Enter}')
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(stored(backend)).toHaveLength(0)
})

it('keeps the rows I have not answered, or the ones I have', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const task = regression(backend)
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  await user.type(await screen.findByLabelText('Value of row 2'), '100{Enter}')
  await waitFor(() => expect(stored(backend)).toHaveLength(1))
  await user.click(screen.getByRole('button', { name: 'To do' }))
  await waitFor(() => expect(cities()).toEqual(['Paris', 'Nice', 'Lille']))
  await user.click(screen.getByRole('button', { name: 'Done' }))
  await waitFor(() => expect(cities()).toEqual(['Lyon']))
  await user.click(screen.getByRole('button', { name: 'All rows' }))
  await waitFor(() => expect(cities()).toHaveLength(4))
})

it('sorts by a column, then the other way, then stops, with the missing values last', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const task = regression(backend)
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  await screen.findByText('Paris')
  await user.click(screen.getByRole('button', { name: 'Sort by price' }))
  await waitFor(() => expect(prices()).toEqual(['90', '150', '300', 'n/a']))
  expect(screen.getByRole('columnheader', { name: /price/ })).toHaveAttribute('aria-sort', 'ascending')
  await user.click(screen.getByRole('button', { name: 'Sort by price' }))
  await waitFor(() => expect(prices()).toEqual(['300', '150', '90', 'n/a']))
  await user.click(screen.getByRole('button', { name: 'Sort by price' }))
  await waitFor(() => expect(cities()).toEqual(['Paris', 'Lyon', 'Nice', 'Lille']))
})

it('goes to another split', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const task = grading(backend)
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  await user.click(await screen.findByRole('button', { name: 'test' }))
  expect(await screen.findByText('Brest')).toBeInTheDocument()
  expect(screen.queryByText('Paris')).not.toBeInTheDocument()
  expect(screen.getByText('Rows 1–1 of 1')).toBeInTheDocument()
})

it('does not let anyone answer a table whose task is closed', async () => {
  const backend = await open()
  const task = grading(backend)
  task.status = 'closed'
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  expect(await screen.findByLabelText('Label of row 1')).toBeDisabled()
})
