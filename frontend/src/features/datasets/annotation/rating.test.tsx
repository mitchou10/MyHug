import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset, SeedTask } from '@/test/fakeDatasetsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

const SIGNS: SeedDataset = {
  owner: 'bob', name: 'signs', modality: 'image', description: 'Street signs.', columns: ['image', 'width', 'height'],
  splits: { train: [['train/a.png', 640, 480], ['train/b.jpg', 320, 200]] },
}
const QUALITY: SeedTask = { dataset: 'bob/signs', name: 'Quality', type: 'image_rating', scale: { min: 1, max: 5, step: 1, min_label: 'bad', max_label: 'great' }, createdBy: 'bob' }

async function open(path: string, tasks: SeedTask[] = [QUALITY]) {
  const backend = stubBackend(bob, undefined, { datasets: [SIGNS], tasks })
  const router = renderApp(path)
  await screen.findByRole('button', { name: 'Open the user menu' })
  const task = (name: string) => backend.datasets.tasks.find((t) => t.wire.name === name)!
  return { ...backend, router, task, go: (name: string) => router.navigate(`/datasets/bob/signs/annotate/${task(name).wire.id}`) }
}

it('makes a rating with its scale and no labels', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs', [])
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  await user.type(within(dialog).getByLabelText('Name'), 'Quality')
  await user.click(within(dialog).getByRole('button', { name: /Image rating/ }))
  expect(within(dialog).queryByRole('button', { name: 'Add a label' })).not.toBeInTheDocument()
  expect(within(dialog).getByLabelText('Minimum')).toBeInTheDocument()
  await user.click(within(dialog).getByRole('button', { name: 'Create' }))
  await waitFor(() => expect(b.datasets.tasks).toHaveLength(1))
  expect(b.datasets.tasks[0].wire).toMatchObject({ type: 'image_rating', config: { min: 0, max: 10, step: 1 } })
  expect(b.datasets.tasks[0].wire.labels).toEqual([])
})

it('rates an image with a key, then with the slider, and goes to the next image', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs')
  b.go('Quality')
  await screen.findByAltText('Image train/a.png')
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled()
  expect(screen.getByText('1 · bad')).toBeInTheDocument()
  await user.keyboard('4')
  expect(screen.getByRole('spinbutton', { name: 'Value' })).toHaveValue(4)
  await user.keyboard('{Enter}')
  expect(await screen.findByAltText('Image train/b.jpg')).toBeInTheDocument()
  expect([...b.task('Quality').answers.values()][0]).toMatchObject({ row_index: 0, value: 4, label_id: null })
  fireEvent.change(screen.getByRole('slider'), { target: { value: '2' } })
  await user.keyboard('{Enter}')
  await waitFor(() => expect(b.task('Quality').answers.size).toBe(2))
  expect([...b.task('Quality').answers.values()][1]).toMatchObject({ row_index: 1, value: 2 })
})

it('keeps the number inside of the scale', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/signs')
  b.go('Quality')
  await screen.findByAltText('Image train/a.png')
  await user.type(screen.getByRole('spinbutton', { name: 'Value' }), '99')
  expect(screen.getByRole('spinbutton', { name: 'Value' })).toHaveValue(5)
})
