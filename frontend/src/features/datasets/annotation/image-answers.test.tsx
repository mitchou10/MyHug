import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset, SeedTask } from '@/test/fakeDatasetsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

const SIGNS: SeedDataset = {
  owner: 'bob', name: 'signs', modality: 'image', description: 'Street signs.', columns: ['image', 'width', 'height'],
  splits: { train: [['train/a.png', 640, 480], ['train/b.jpg', 320, 200], ['train/c.png', 10, 10]], test: [['test/d.png', 50, 40]] },
}
const KIND: SeedTask = { dataset: 'bob/signs', name: 'Kind', type: 'image_classification', labels: ['stop', 'yield', 'speed'], createdBy: 'bob' }
const TAGS: SeedTask = { dataset: 'bob/signs', name: 'Tags', type: 'image_classification', labels: ['red', 'round'], multiple: true, createdBy: 'bob' }
const DESCRIBE: SeedTask = { dataset: 'bob/signs', name: 'Describe', type: 'image_caption', createdBy: 'bob' }
const ASK: SeedTask = { dataset: 'bob/signs', name: 'Ask', type: 'image_vqa', createdBy: 'bob' }

async function open(path: string, tasks: SeedTask[] = [KIND, TAGS, DESCRIBE, ASK]) {
  const backend = stubBackend(bob, undefined, { datasets: [SIGNS], tasks })
  const router = renderApp(path)
  await screen.findByRole('button', { name: 'Open the user menu' })
  const task = (name: string) => backend.datasets.tasks.find((t) => t.wire.name === name)!
  return { ...backend, router, task, go: (name: string) => router.navigate(`/datasets/bob/signs/annotate/${task(name).wire.id}`) }
}

it('lists the tasks of a dataset of images and makes one of each kind', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs', [])
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  expect(within(dialog).queryByRole('button', { name: /Regression/ })).not.toBeInTheDocument() // only what images are asked
  expect(within(dialog).queryByLabelText('Column of the text')).not.toBeInTheDocument()
  await user.type(within(dialog).getByLabelText('Name'), 'Tags')
  await user.click(within(dialog).getByLabelText('An image may have several labels'))
  for (const label of ['red', 'round']) {
    await user.click(within(dialog).getByRole('button', { name: 'Add a label' }))
    const inner = (await screen.findAllByRole('dialog')).at(-1)!
    await user.type(within(inner).getByLabelText('Label name'), label)
    await user.click(within(inner).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.getAllByRole('dialog')).toHaveLength(1))
  }
  await user.click(within(dialog).getByRole('button', { name: 'Create' }))
  expect(await screen.findByText('Tags')).toBeInTheDocument()
  expect(b.datasets.tasks[0].wire).toMatchObject({ type: 'image_classification', config: { multiple: true } })
  expect(b.datasets.tasks[0].wire.labels.map((l) => l.name)).toEqual(['red', 'round'])
})

it('shows the image of the row with its size', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs')
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  expect(await screen.findByText('Kind')).toBeInTheDocument()
  b.go('Kind')
  const image = await screen.findByAltText('Image train/a.png')
  expect(image).toHaveAttribute('src', '/api/datasets/bob/signs/files/train/a.png?version=1')
  expect(image).toHaveAttribute('width', '640')
  expect(image).toHaveAttribute('height', '480')
  expect(screen.getByText('Row 1 of 3')).toBeInTheDocument()
})

it('classifies an image with one label, with the keys, and goes to the next image', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs')
  b.go('Kind')
  await screen.findByAltText('Image train/a.png')
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled()
  await user.keyboard('2')
  expect(screen.getByRole('button', { name: /yield/ })).toHaveAttribute('aria-pressed', 'true')
  await user.keyboard('1') // one label: the new choice replaces the old one
  expect(screen.getByRole('button', { name: /yield/ })).toHaveAttribute('aria-pressed', 'false')
  await user.keyboard('{Enter}')
  expect(await screen.findByAltText('Image train/b.jpg')).toBeInTheDocument()
  const [stored] = [...b.task('Kind').answers.values()]
  expect(stored).toMatchObject({ split: 'train', row_index: 0, label_id: b.task('Kind').wire.labels[0].id, labels: [] })
  expect(await screen.findByText('1 / 4 annotated by you')).toBeInTheDocument()
})

it('gives my answer back when I come to the image again, and takes it back', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs')
  b.go('Kind')
  await screen.findByAltText('Image train/a.png')
  await user.click(screen.getByRole('button', { name: /speed/ }))
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await screen.findByAltText('Image train/b.jpg')
  await user.click(screen.getByRole('button', { name: 'Previous' }))
  expect(await screen.findByRole('button', { name: /speed/ })).toHaveAttribute('aria-pressed', 'true')
  await user.click(screen.getByRole('button', { name: /Remove my answer/ }))
  await waitFor(() => expect(b.task('Kind').answers.size).toBe(0))
  expect(await screen.findByRole('button', { name: /speed/ })).toHaveAttribute('aria-pressed', 'false')
})

it('chooses several labels when the task allows them', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs')
  b.go('Tags')
  await screen.findByAltText('Image train/a.png')
  expect(screen.getByText('Choose every label that applies.')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /red/ }))
  await user.click(screen.getByRole('button', { name: /round/ }))
  await user.click(screen.getByRole('button', { name: /red/ })) // chosen again: taken away
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(b.task('Tags').answers.size).toBe(1))
  expect([...b.task('Tags').answers.values()][0]).toMatchObject({ label_id: null, labels: [b.task('Tags').wire.labels[1].id] })
})

it('describes an image with one or several sentences', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs')
  b.go('Describe')
  await screen.findByAltText('Image train/a.png')
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled()
  await user.type(screen.getByLabelText('Description 1'), '  A stop sign. ')
  await user.click(screen.getByRole('button', { name: 'Add another description' }))
  await user.type(screen.getByLabelText('Description 2'), 'Red and white')
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(b.task('Describe').answers.size).toBe(1))
  expect([...b.task('Describe').answers.values()][0].captions).toEqual(['A stop sign.', 'Red and white'])
})

it('asks questions about an image and types the answers', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs')
  b.go('Ask')
  await screen.findByAltText('Image train/a.png')
  await user.type(screen.getByLabelText('Question 1'), 'What does it say?')
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled() // a question needs its answer
  await user.type(screen.getByLabelText('Answer 1'), 'STOP')
  await user.click(screen.getByRole('button', { name: 'Add a question' }))
  await user.type(screen.getByLabelText('Question 2'), 'What colour?')
  await user.type(screen.getByLabelText('Answer 2'), 'Red')
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(b.task('Ask').answers.size).toBe(1))
  expect([...b.task('Ask').answers.values()][0].pairs.map((p) => [p.question, p.answer])).toEqual([['What does it say?', 'STOP'], ['What colour?', 'Red']])
})

it('reads the other split of the images', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs')
  b.go('Kind')
  await screen.findByAltText('Image train/a.png')
  await user.click(screen.getByRole('button', { name: 'test' }))
  expect(await screen.findByAltText('Image test/d.png')).toBeInTheDocument()
})

// ---- the proposals of a model

it('offers the pre-annotation for the tasks on images a model can answer, and not for the others', async () => {
  const user = userEvent.setup()
  await open('/datasets/bob/signs', [KIND, { ...KIND, name: 'Boxes', type: 'image_detection' }])
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  expect(await screen.findByText('Boxes')).toBeInTheDocument()
  const buttons = await screen.findAllByRole('button', { name: 'Pre-annotation' })
  expect(buttons).toHaveLength(1) // the task of labels, not the one of shapes
  await user.click(buttons[0])
  expect(await screen.findByRole('dialog')).toBeInTheDocument()
})

it('starts the form from the proposed label, and the answer says which proposal it corrects', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs')
  const kind = b.task('Kind')
  const run = b.datasets.addRun(kind.wire.id, { model: 'acme/clip', version: '1' })
  const [stop, yieldLabel] = kind.wire.labels
  const proposal = b.datasets.addProposal(run.id, 'train', 0, { label_id: stop.id }, 0.8)
  b.go('Kind')
  await screen.findByAltText('Image train/a.png')
  expect(await screen.findByText(/acme\/clip/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /stop/ })).toHaveAttribute('aria-pressed', 'true')
  await user.click(screen.getByRole('button', { name: /yield/ }))
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(kind.answers.size).toBe(1))
  expect([...kind.answers.values()][0]).toMatchObject({ label_id: yieldLabel.id, origin: 'model_edited', proposal_id: proposal.id })
})

it('keeps a proposed label as it was with one click', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs')
  const kind = b.task('Kind')
  const run = b.datasets.addRun(kind.wire.id, { model: 'acme/clip', version: '1' })
  b.datasets.addProposal(run.id, 'train', 0, { label_id: kind.wire.labels[1].id })
  b.go('Kind')
  await screen.findByAltText('Image train/a.png')
  await user.click(await screen.findByRole('button', { name: 'Validate as it is' }))
  await waitFor(() => expect(kind.answers.size).toBe(1))
  expect([...kind.answers.values()][0]).toMatchObject({ label_id: kind.wire.labels[1].id, origin: 'model_accepted' })
})

it('starts from the proposed labels of a task that allows several, and from the proposed descriptions and questions', async () => {
  const b = await open('/datasets/bob/signs')
  const tags = b.task('Tags'), describe = b.task('Describe'), ask = b.task('Ask')
  b.datasets.addProposal(b.datasets.addRun(tags.wire.id, { model: 'm' }).id, 'train', 0, { labels: tags.wire.labels.map((l) => l.id) })
  b.datasets.addProposal(b.datasets.addRun(describe.wire.id, { model: 'm' }).id, 'train', 0, { captions: ['A red sign'] })
  b.datasets.addProposal(b.datasets.addRun(ask.wire.id, { model: 'm' }).id, 'train', 0, { pairs: [{ question: 'What does it say?', answer: 'stop' }] })
  b.go('Tags')
  await screen.findByAltText('Image train/a.png')
  expect(await screen.findByRole('button', { name: /red/ })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('button', { name: /round/ })).toHaveAttribute('aria-pressed', 'true')
  b.go('Describe')
  expect(await screen.findByDisplayValue('A red sign')).toBeInTheDocument()
  b.go('Ask')
  expect(await screen.findByDisplayValue('What does it say?')).toBeInTheDocument()
  expect(screen.getByDisplayValue('stop')).toBeInTheDocument()
})
