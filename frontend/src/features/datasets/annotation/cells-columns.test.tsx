import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset } from '@/test/fakeDatasetsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

const PRICES: SeedDataset = {
  owner: 'bob', name: 'prices', modality: 'tabular', columns: ['id', 'city', 'price'],
  splits: { train: [['h1', 'Paris', 300], ['h2', 'Lyon', 150], ['h3', 'Nice', 'n/a']] },
}

async function open() {
  const backend = stubBackend(bob, undefined, { datasets: [PRICES], tasks: [] })
  const router = renderApp('/datasets/bob/prices')
  await screen.findByRole('button', { name: 'Open the user menu' })
  return { ...backend, router }
}

type Backend = Awaited<ReturnType<typeof open>>
const review = (b: Backend) => b.datasets.addTask({ dataset: 'bob/prices', name: 'Review', type: 'cell_review', labels: ['wrong', 'missing'], createdBy: 'bob' })
const describing = (b: Backend) => b.datasets.addTask({ dataset: 'bob/prices', name: 'Columns', type: 'column_schema', labels: ['feature', 'target'], createdBy: 'bob' })
const stored = (b: Backend) => [...b.datasets.tasks[0].answers.values()]

// ---- making the tasks

it('makes a review of cells and a description of the columns, without any text column', async () => {
  const user = userEvent.setup()
  const backend = await open()
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  for (const [kind, name, label] of [[/Cell review/, 'Check', 'wrong'], [/Column schema/, 'Describe', 'target']] as const) {
    await user.click(await screen.findByRole('button', { name: /New/ }))
    const dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: kind }))
    expect(within(dialog).queryByLabelText('Column of the text')).not.toBeInTheDocument()
    await user.type(within(dialog).getByLabelText('Name'), name)
    expect(within(dialog).getByRole('button', { name: 'Create' })).toBeDisabled() // a label is needed
    await user.click(within(dialog).getByRole('button', { name: 'Add a label' }))
    const inner = (await screen.findAllByRole('dialog')).at(-1)!
    await user.type(within(inner).getByLabelText('Label name'), label)
    await user.click(within(inner).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.getAllByRole('dialog')).toHaveLength(1))
    await user.click(within(dialog).getByRole('button', { name: 'Create' }))
    expect(await screen.findByText(name)).toBeInTheDocument()
  }
  expect(backend.datasets.tasks.map((t) => [t.wire.type, t.wire.labels.map((l) => l.name)])).toEqual([['cell_review', ['wrong']], ['column_schema', ['target']]])
})

// ---- the review of cells

it('flags the cells of a row with their problem and their corrected value', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const task = review(backend)
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  await user.click(await screen.findByRole('button', { name: 'Review of row 3' }))
  const dialog = await screen.findByRole('dialog')
  expect(within(dialog).getByText('Now: n/a')).toBeInTheDocument()
  expect(within(dialog).getByRole('button', { name: 'Save' })).toBeDisabled() // nothing flagged
  await user.selectOptions(within(dialog).getByLabelText('Problem with price'), 'missing')
  await user.type(within(dialog).getByLabelText('Corrected value of price'), '120')
  await user.type(within(dialog).getByLabelText('Reason for price'), 'not a price')
  await user.click(within(dialog).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(stored(backend)).toHaveLength(1))
  expect(stored(backend)[0]).toMatchObject({ row_index: 2, cells: [{ column: 'price', original_value: 'n/a', corrected_value: '120', reason: 'not a price' }] })
  expect(await screen.findByRole('button', { name: 'Review of row 3' })).toHaveTextContent('1 flagged')
  expect(screen.getByTitle('n/a → 120')).toBeInTheDocument() // the flagged cell shows what it should be
})

it('warns about a corrected value that breaks the formats of its column, and still saves it', async () => {
  const user = userEvent.setup()
  const backend = await open()
  backend.datasets.datasets[0].schema.price = { value_type: 'number', formats: ['D+'] }
  const task = review(backend)
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  await user.click(await screen.findByRole('button', { name: 'Review of row 1' }))
  const dialog = await screen.findByRole('dialog')
  await user.selectOptions(within(dialog).getByLabelText('Problem with price'), 'wrong')
  await user.type(within(dialog).getByLabelText('Corrected value of price'), 'abc')
  expect(await within(dialog).findByRole('status')).toHaveTextContent('Does not match D+')
  await user.click(within(dialog).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(stored(backend)).toHaveLength(1))
  expect(stored(backend)[0].cells[0].corrected_value).toBe('abc')
  expect(stored(backend)[0].cell_warnings).toHaveLength(1)
})

it('takes the flags of a row back, and keeps the rows I flagged apart', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const task = review(backend)
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  for (const n of [1, 3]) {
    await user.click(await screen.findByRole('button', { name: `Review of row ${n}` }))
    const dialog = await screen.findByRole('dialog')
    await user.selectOptions(within(dialog).getByLabelText('Problem with city'), 'wrong')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  }
  expect(stored(backend)).toHaveLength(2)
  await user.click(screen.getByRole('button', { name: 'Flagged' }))
  await waitFor(() => expect(screen.getAllByRole('row')).toHaveLength(3)) // the header and two rows
  await user.click(screen.getByRole('button', { name: 'Review of row 1' }))
  await user.click(await screen.findByRole('button', { name: 'Remove my review' }))
  await waitFor(() => expect(stored(backend)).toHaveLength(1))
})

// ---- the description of the columns

it('describes a column, and counts the columns I described', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const task = describing(backend)
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  expect(await screen.findByText('0 / 3 columns described by you')).toBeInTheDocument()
  await user.selectOptions(screen.getByLabelText('Role', { selector: '#col-price-role' }), 'target')
  await user.selectOptions(screen.getByLabelText('Value type', { selector: '#col-price-type' }), 'amount')
  await user.type(screen.getByLabelText('Unit', { selector: '#col-price-unit' }), '€')
  await user.click(screen.getByRole('button', { name: 'Save price' }))
  await waitFor(() => expect(backend.datasets.tasks[0].columns.size).toBe(1))
  expect([...backend.datasets.tasks[0].columns.values()][0]).toMatchObject({ column: 'price', value_type: 'amount', unit: '€', role_label_id: task.labels[1].id })
  expect(await screen.findByText('1 / 3 columns described by you')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Remove my description' }))
  await waitFor(() => expect(backend.datasets.tasks[0].columns.size).toBe(0))
})

it('lets the people who edit the dataset apply a proposal, and shows where people disagree', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const task = describing(backend)
  const proposal = (annotator: string, value_type: string) => ({ column: 'price', annotator, annotator_username: annotator, role_label_id: task.labels[1].id, value_type, formats: [], unit: null, description: '', updated_at: '2026-11-02T09:00:00Z' })
  backend.datasets.tasks[0].columns.set('eve/price', proposal('eve', 'number'))
  backend.datasets.tasks[0].columns.set('joe/price', proposal('joe', 'amount'))
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  expect(await screen.findByText(/They differ: type/)).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Apply the proposal of joe to price' }))
  await waitFor(() => expect(backend.datasets.datasets[0].schema.price).toMatchObject({ value_type: 'amount', role: 'target' }))
})

it('does not show the proposals to someone who cannot edit the dataset', async () => {
  const backend = stubBackend(bob, undefined, { datasets: [{ ...PRICES, owner: 'lab' }], tasks: [] })
  const router = renderApp('/datasets/lab/prices')
  await screen.findByRole('button', { name: 'Open the user menu' })
  const task = backend.datasets.addTask({ dataset: 'lab/prices', name: 'Columns', type: 'column_schema', labels: ['feature'], createdBy: 'lab' })
  router.navigate(`/datasets/lab/prices/annotate/${task.id}`)
  expect(await screen.findByText('0 / 3 columns described by you')).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Proposals' })).not.toBeInTheDocument()
})

it('does not let anyone describe a column when the task is closed', async () => {
  const backend = await open()
  const task = describing(backend)
  task.status = 'closed'
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  expect(await screen.findByRole('button', { name: 'Save price' })).toBeDisabled()
})

// ---- the proposals of a model for the columns

it('starts a column from the proposal of a model, and says whether it was kept or corrected', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const task = describing(backend)
  const run = backend.datasets.addRun(task.id, { model: 'acme/columns', version: '1' })
  const target = task.labels[1].id
  backend.datasets.addProposal(run.id, 'columns', 2, { column: { name: 'price', role_label_id: target, value_type: 'amount', formats: [], unit: 'EUR', description: 'Rent' } }, 0.8)
  backend.datasets.addProposal(run.id, 'columns', 1, { column: { name: 'city', role_label_id: null, value_type: 'text', formats: [], unit: null, description: '' } }, 0.4)
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  expect(await screen.findByRole('button', { name: 'Keep the proposal for price' })).toBeInTheDocument()
  expect(screen.getByLabelText('Unit', { selector: '#col-price-unit' })).toHaveValue('EUR')
  expect(screen.getByLabelText('Value type', { selector: '#col-price-type' })).toHaveValue('amount')
  expect(backend.datasets.tasks[0].columns.size).toBe(0) // a proposal is not a description
  await user.click(screen.getByRole('button', { name: 'Keep the proposal for price' }))
  await waitFor(() => expect(backend.datasets.tasks[0].columns.size).toBe(1))
  await user.clear(screen.getByLabelText('Unit', { selector: '#col-city-unit' }))
  await user.type(screen.getByLabelText('Unit', { selector: '#col-city-unit' }), 'km')
  await user.click(screen.getByRole('button', { name: 'Save city' }))
  await waitFor(() => expect(backend.datasets.tasks[0].columns.size).toBe(2))
  expect(backend.datasets.tasks[0].decisions.map((d) => d.outcome).sort()).toEqual(['accepted', 'edited'])
  expect(screen.queryByRole('button', { name: /Keep the proposal/ })).not.toBeInTheDocument()
})

it('rejects the proposal of a model for a column', async () => {
  const user = userEvent.setup()
  const backend = await open()
  const task = describing(backend)
  const run = backend.datasets.addRun(task.id, { model: 'acme/columns', version: '1' })
  backend.datasets.addProposal(run.id, 'columns', 1, { column: { name: 'city', role_label_id: null, value_type: 'text', formats: [], unit: null, description: '' } }, 0.4)
  backend.router.navigate(`/datasets/bob/prices/annotate/${task.id}`)
  await user.click(await screen.findByRole('button', { name: 'Reject the proposal for city' }))
  await waitFor(() => expect(backend.datasets.tasks[0].decisions.map((d) => d.outcome)).toEqual(['rejected']))
  await waitFor(() => expect(screen.queryByRole('button', { name: /Keep the proposal/ })).not.toBeInTheDocument())
  expect(backend.datasets.tasks[0].columns.size).toBe(0)
})
