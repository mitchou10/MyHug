import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeAll, expect, it } from 'vitest'
import type { SeedDataset, SeedTask } from '@/test/fakeDatasetsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

// jsdom has no geometry for SVG: a point of the screen is a point of the drawing (the image is 640 × 480).
beforeAll(() => {
  const proto = SVGSVGElement.prototype as unknown as Record<string, unknown>
  proto.createSVGPoint = () => ({ x: 0, y: 0, matrixTransform() { return { x: this.x, y: this.y } } })
  proto.getScreenCTM = () => ({ inverse: () => ({}) })
  proto.setPointerCapture = () => {}
})

const SIGNS: SeedDataset = {
  owner: 'bob', name: 'signs', modality: 'image', description: 'Street signs.', columns: ['image', 'width', 'height'],
  splits: { train: [['train/a.png', 640, 480], ['train/b.jpg', 320, 200]] },
}
const LABELS = ['stop', 'yield']
const DETECT: SeedTask = { dataset: 'bob/signs', name: 'Detect', type: 'image_detection', labels: LABELS, createdBy: 'bob' }
const LINES: SeedTask = { dataset: 'bob/signs', name: 'Lines', type: 'image_polyline', labels: LABELS, createdBy: 'bob' }
const SMALL: SeedTask = { dataset: 'bob/signs', name: 'Small', type: 'image_segmentation', labels: LABELS, maxPoints: 3, createdBy: 'bob' }
const POINTS: SeedTask = { dataset: 'bob/signs', name: 'Points', type: 'image_keypoints', labels: ['top', 'foot'], createdBy: 'bob' }

async function open(path = '/datasets/bob/signs', tasks: SeedTask[] = [DETECT, LINES, SMALL, POINTS]) {
  const backend = stubBackend(bob, undefined, { datasets: [SIGNS], tasks })
  const router = renderApp(path)
  await screen.findByRole('button', { name: 'Open the user menu' })
  const task = (name: string) => backend.datasets.tasks.find((t) => t.wire.name === name)!
  return { ...backend, router, task, go: (name: string) => router.navigate(`/datasets/bob/signs/annotate/${task(name).wire.id}`) }
}

const board = () => document.querySelector('svg.touch-none') as SVGSVGElement
/** A click on the drawing, in pixels of the 640 × 480 image. */
const click = (x: number, y: number) => fireEvent.pointerDown(board(), { clientX: x, clientY: y, pointerId: 1 })

it('makes a task of each kind of shapes, with the most points of a shape', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs', [])
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  for (const kind of ['Object detection', 'Segmentation', 'Lines', 'Keypoints']) expect(within(dialog).getByRole('button', { name: new RegExp(kind) })).toBeInTheDocument()
  await user.click(within(dialog).getByRole('button', { name: /Segmentation/ }))
  await user.type(within(dialog).getByLabelText('Name'), 'Regions')
  await user.type(within(dialog).getByLabelText(/Most points/), '12')
  await user.click(within(dialog).getByRole('button', { name: 'Add a label' }))
  const inner = (await screen.findAllByRole('dialog')).at(-1)!
  await user.type(within(inner).getByLabelText('Label name'), 'sky')
  await user.click(within(inner).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.getAllByRole('dialog')).toHaveLength(1))
  await user.click(within(dialog).getByRole('button', { name: 'Create' }))
  expect(await screen.findByText('Regions')).toBeInTheDocument()
  expect(b.datasets.tasks[0].wire).toMatchObject({ type: 'image_segmentation', config: { max_points: 12 } })
})

it('draws a polygon on the image and saves it as fractions of the image', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.go('Detect')
  expect(await screen.findByText(/train\/a\.png · 640×480/)).toBeInTheDocument()
  expect(document.querySelector('svg.touch-none image')).toHaveAttribute('href', '/api/datasets/bob/signs/files/train/a.png?version=1')
  for (const [x, y] of [[64, 48], [320, 48], [320, 240]]) click(x, y)
  await user.keyboard('{Enter}') // closes the shape
  expect(await screen.findByText('3 points')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(b.task('Detect').answers.size).toBe(1))
  const [saved] = [...b.task('Detect').answers.values()]
  expect(saved.objects).toEqual([{ label_id: b.task('Detect').wire.labels[0].id, points: [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5]], reason: null }])
})

it('draws a box with the rectangle, takes the label chosen, and takes a shape away', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.go('Detect')
  await screen.findByText(/train\/a\.png/)
  await user.keyboard('2r')
  fireEvent.pointerDown(board(), { clientX: 64, clientY: 48, pointerId: 1 })
  fireEvent.pointerMove(board(), { clientX: 320, clientY: 240, pointerId: 1 })
  fireEvent.pointerUp(board(), { clientX: 320, clientY: 240, pointerId: 1 })
  expect(await screen.findByText('4 points')).toBeInTheDocument()
  expect(screen.getByText('yield', { selector: 'span.rounded-full' })).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Remove the shape' }))
  expect(screen.queryByText('4 points')).not.toBeInTheDocument()
})

it('gives my shapes back when I come to the image again', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.go('Lines')
  await screen.findByText(/train\/a\.png/)
  click(64, 48); click(320, 240)
  await user.keyboard('{Enter}')
  expect(await screen.findByText('2 points')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await screen.findByText(/train\/b\.jpg/)
  await user.click(screen.getByRole('button', { name: 'Previous' }))
  expect(await screen.findByText('2 points')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /Remove my answer/ }))
  await waitFor(() => expect(b.task('Lines').answers.size).toBe(0))
  await waitFor(() => expect(screen.queryByText('2 points')).not.toBeInTheDocument())
})

it('does not close a shape that has more points than the task allows', async () => {
  const b = await open()
  b.go('Small')
  await screen.findByText(/train\/a\.png/)
  for (const [x, y] of [[64, 48], [320, 48], [320, 240], [64, 240]]) click(x, y)
  fireEvent.keyDown(document.body, { key: 'Enter' })
  expect(screen.queryByText('4 points')).not.toBeInTheDocument()
  expect(b.task('Small').answers.size).toBe(0)
})

it('places the points of two instances and saves them in order', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.go('Points')
  await screen.findByText(/train\/a\.png/)
  click(320, 48); click(320, 432) // the first instance: top, then foot
  click(64, 96); click(64, 384) // the second
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(b.task('Points').answers.size).toBe(1))
  const [top, foot] = b.task('Points').wire.labels.map((l) => l.id)
  const [saved] = [...b.task('Points').answers.values()]
  expect(saved.keypoints).toEqual([
    { instance: 0, label_id: top, x: 0.5, y: 0.1, occluded: false }, { instance: 0, label_id: foot, x: 0.5, y: 0.9, occluded: false },
    { instance: 1, label_id: top, x: 0.1, y: 0.2, occluded: false }, { instance: 1, label_id: foot, x: 0.1, y: 0.8, occluded: false },
  ])
  expect(await screen.findByText(/train\/b\.jpg/)).toBeInTheDocument() // the answer is sent: on to the next image
})

it('offers the formats an editor can export a task to, and not to the others', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs')
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  const card = (await screen.findByText('Detect')).closest('[data-slot="card"]') as HTMLElement
  const formats = within(card).getAllByRole('link').filter((a) => a.hasAttribute('download'))
  expect(formats.map((a) => [a.textContent, a.getAttribute('href')])).toEqual(['coco', 'yolo', 'voc'].map((f) => [f, `/api/tasks/${b.task('Detect').wire.id}/export?format=${f}`]))
})

it('starts from the shapes a model proposed, and says whether they were kept or corrected', async () => {
  const user = userEvent.setup()
  const b = await open()
  const detect = b.task('Detect'), points = b.task('Points')
  const [stop] = detect.wire.labels
  const box = { label_id: stop.id, points: [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5], [0.1, 0.5]] as [number, number][] }
  const proposal = b.datasets.addProposal(b.datasets.addRun(detect.wire.id, { model: 'acme/yolo', version: '1' }).id, 'train', 0, { objects: [box] }, 0.7)
  b.datasets.addProposal(b.datasets.addRun(points.wire.id, { model: 'acme/pose', version: '1' }).id, 'train', 0, { keypoints: [{ instance: 0, label_id: points.wire.labels[0].id, x: 0.5, y: 0.2, occluded: false }] }, 0.6)
  b.go('Detect')
  expect(await screen.findByText(/acme\/yolo/)).toBeInTheDocument()
  expect(await screen.findByText('4 points')).toBeInTheDocument() // the box is drawn, and can be moved or removed
  await user.click(screen.getByRole('button', { name: 'Remove the shape' })) // a correction
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(detect.answers.size).toBe(1))
  expect([...detect.answers.values()][0]).toMatchObject({ objects: [], origin: 'model_edited', proposal_id: proposal.id })
  b.go('Points')
  expect(await screen.findByText(/acme\/pose/)).toBeInTheDocument()
  await user.click(await screen.findByRole('button', { name: 'Validate as it is' }))
  await waitFor(() => expect(points.answers.size).toBe(1))
  expect([...points.answers.values()][0]).toMatchObject({ origin: 'model_accepted' })
})

/** The tool that outlines: a press and a release on the drawing (a click, or a box when it moved). */
const point = (x: number, y: number, to?: [number, number]) => {
  fireEvent.pointerDown(board(), { clientX: x, clientY: y, pointerId: 1 })
  if (to) fireEvent.pointerMove(board(), { clientX: to[0], clientY: to[1], pointerId: 1 })
  fireEvent.pointerUp(board(), { pointerId: 1 })
}

it('outlines an object from a click when a preannotator is there, and the polygon is corrected like a drawn one', async () => {
  const user = userEvent.setup()
  const b = await open()
  const seg = b.task('Small')
  b.datasets.outliner.available = true
  b.datasets.outliner.polygon = [[0.2, 0.2], [0.6, 0.2], [0.6, 0.7]]
  b.go('Small')
  await user.click(await screen.findByRole('button', { name: /Click to outline/ }))
  point(320, 240) // a click on the object: 0.5, 0.5
  expect(await screen.findByText('3 points')).toBeInTheDocument()
  expect(b.datasets.outliner.calls[0]).toMatchObject({ points: [{ x: 0.5, y: 0.5, positive: true }], box: null, label_id: seg.wire.labels[0].id })
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(seg.answers.size).toBe(1))
  expect([...seg.answers.values()][0]).toMatchObject({ origin: 'human', proposal_id: null, objects: [{ label_id: seg.wire.labels[0].id }] })
})

it('asks for the outline of a box when one is dragged', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.outliner.available = true
  b.go('Detect')
  await user.click(await screen.findByRole('button', { name: /Click to outline/ }))
  point(64, 48, [320, 240])
  await screen.findByText('4 points')
  expect(b.datasets.outliner.calls[0]).toMatchObject({ points: [], box: [0.1, 0.1, 0.5, 0.5] })
})

it('shows no tool to outline without a preannotator', async () => {
  const b = await open()
  b.go('Small')
  await screen.findByRole('button', { name: /Polygon/ })
  expect(screen.queryByRole('button', { name: /Click to outline/ })).not.toBeInTheDocument()
})

it('says why a call failed, so that one goes on by hand', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.outliner.available = true
  b.datasets.outliner.error = { status: 504, detail: 'The preannotator did not answer in time: draw by hand, or try again' }
  b.go('Small')
  await user.click(await screen.findByRole('button', { name: /Click to outline/ }))
  point(100, 100)
  expect(await screen.findByRole('alert')).toHaveTextContent('did not answer in time')
  expect(screen.getByRole('alert')).toHaveTextContent('Draw it by hand.')
  await user.click(screen.getByRole('button', { name: /Polygon/ })) // the person goes on by hand
  click(100, 100); click(300, 100); click(300, 300); click(100, 100)
  expect(await screen.findByText('3 points')).toBeInTheDocument()
})
