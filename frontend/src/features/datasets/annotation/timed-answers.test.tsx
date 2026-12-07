import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset, SeedTask } from '@/test/fakeDatasetsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

const BIRDS: SeedDataset = {
  owner: 'bob', name: 'birds', modality: 'audio', description: 'Bird songs.', columns: ['path'],
  splits: { train: [['train/a.wav'], ['train/b.wav']], test: [['test/c.wav']] },
}
const CLIPS: SeedDataset = { owner: 'bob', name: 'clips', modality: 'video', description: 'Clips.', columns: ['path'], splits: { train: [['a.mp4']] } }
const STORES: SeedDataset = { owner: 'bob', name: 'stores', modality: 'timeseries', description: 'Sales.', columns: ['path'], splits: { train: [['store-01/a12'], ['store-02/a13']] } }
const SONG: SeedTask = { dataset: 'bob/birds', name: 'Song', type: 'audio_classification', labels: ['bird', 'noise'], createdBy: 'bob' }
const CLIP: SeedTask = { dataset: 'bob/clips', name: 'Clip', type: 'video_caption', createdBy: 'bob' }
const SALES: SeedTask = { dataset: 'bob/stores', name: 'Sales', type: 'timeseries_classification', labels: ['normal', 'odd'], createdBy: 'bob' }

async function open(path: string, datasets: SeedDataset[], tasks: SeedTask[]) {
  const backend = stubBackend(bob, undefined, { datasets, tasks })
  const router = renderApp(path)
  await screen.findByRole('button', { name: 'Open the user menu' })
  return { ...backend, router, task: (name: string) => backend.datasets.tasks.find((t) => t.wire.name === name)! }
}

it('plays the sound of the row and answers it with a label', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/birds', [BIRDS], [SONG])
  b.router.navigate(`/datasets/bob/birds/annotate/${b.task('Song').wire.id}`)
  const player = await screen.findByLabelText('Sound train/a.wav')
  expect(player).toHaveAttribute('src', '/api/datasets/bob/birds/files/train/a.wav?version=1&format=stream')
  expect(screen.getByText('Row 1 of 2')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /bird/ }))
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(b.task('Song').answers.get('train/0')).toMatchObject({ status: 'submitted' }))
  expect(await screen.findByLabelText('Sound train/b.wav')).toBeInTheDocument() // on to the next one
})

it('describes a video with captions', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/clips', [CLIPS], [CLIP])
  b.router.navigate(`/datasets/bob/clips/annotate/${b.task('Clip').wire.id}`)
  expect(await screen.findByLabelText('Video a.mp4')).toBeInTheDocument()
  await user.type(screen.getByLabelText('Description 1'), 'a dog runs')
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(b.task('Clip').answers.get('train/0')).toMatchObject({ captions: ['a dog runs'] }))
})

it('shows what is known of a series and answers it', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/stores', [STORES], [SALES])
  b.router.navigate(`/datasets/bob/stores/annotate/${b.task('Sales').wire.id}`)
  const card = await screen.findByLabelText('Series store-01/a12')
  expect(within(card).getByText('2')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /odd/ }))
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(b.task('Sales').answers.get('train/0')).toMatchObject({ status: 'submitted' }))
})

it('offers the tasks of sounds on a dataset of sounds, with no pre-annotation', async () => {
  const user = userEvent.setup()
  await open('/datasets/bob/birds', [BIRDS], [SONG])
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  expect(await screen.findByText('Song')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Pre-annotation' })).not.toBeInTheDocument()
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  expect(within(dialog).queryByRole('button', { name: /Regression/ })).not.toBeInTheDocument()
  expect(within(dialog).queryByLabelText('Column of the text')).not.toBeInTheDocument()
})
