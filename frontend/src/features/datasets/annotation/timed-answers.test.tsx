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

it('offers the tasks of sounds on a dataset of sounds, with a pre-annotation for the kinds a model proposes', async () => {
  const user = userEvent.setup()
  await open('/datasets/bob/birds', [BIRDS], [SONG])
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  expect(await screen.findByText('Song')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Pre-annotation' })).toBeInTheDocument()
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  expect(within(dialog).queryByRole('button', { name: /Regression/ })).not.toBeInTheDocument()
  expect(within(dialog).queryByLabelText('Column of the text')).not.toBeInTheDocument()
})

const NOTES: SeedTask = { dataset: 'bob/birds', name: 'Notes', type: 'audio_transcription', labels: ['agent', 'customer'], tracks: ['voice', 'noise'], createdBy: 'bob' }
const SEGMENTS: SeedTask = { dataset: 'bob/birds', name: 'Segments', type: 'audio_segments', labels: ['bird', 'noise'], createdBy: 'bob' }

it('marks regions of a sound with a label', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/birds', [BIRDS], [SEGMENTS])
  b.router.navigate(`/datasets/bob/birds/annotate/${b.task('Segments').wire.id}`)
  await screen.findByLabelText('Sound train/a.wav')
  expect(screen.getByText('Nothing marked in this one yet.')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Add a region' }))
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled() // a region needs its end and its label
  await user.type(screen.getByLabelText('Start 1'), '0.5')
  await user.type(screen.getByLabelText('End 1'), '1.5')
  await user.selectOptions(screen.getByLabelText('Label 1'), 'bird')
  expect(screen.queryByLabelText('Track 1')).not.toBeInTheDocument() // one track: nothing to choose
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(b.task('Segments').answers.get('train/0')?.regions).toMatchObject([{ start: 0.5, end: 1.5, track: 0 }]))
})

it('transcribes with the text, the speaker and the track', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/birds', [BIRDS], [NOTES])
  b.router.navigate(`/datasets/bob/birds/annotate/${b.task('Notes').wire.id}`)
  await screen.findByLabelText('Sound train/a.wav')
  await user.click(screen.getByRole('button', { name: 'Add a region' }))
  await user.type(screen.getByLabelText('Start 1'), '0')
  await user.type(screen.getByLabelText('End 1'), '2')
  await user.type(screen.getByLabelText('Text 1'), 'hello')
  await user.selectOptions(screen.getByLabelText('Track 1'), 'noise')
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(b.task('Notes').answers.get('train/0')?.regions).toMatchObject([{ text: 'hello', track: 1, label_ids: [] }]))
})

it('asks for the tracks when it makes a task of regions', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/birds', [BIRDS], [])
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  await user.click(within(dialog).getByRole('button', { name: /Labelled segments/ }))
  await user.type(within(dialog).getByLabelText('Name'), 'Cuts')
  await user.type(within(dialog).getByLabelText('Tracks'), 'voice, noise')
  for (const label of ['bird']) {
    await user.click(within(dialog).getByRole('button', { name: 'Add a label' }))
    const inner = (await screen.findAllByRole('dialog')).at(-1)!
    await user.type(within(inner).getByLabelText('Label name'), label)
    await user.click(within(inner).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.getAllByRole('dialog')).toHaveLength(1))
  }
  await user.click(within(dialog).getByRole('button', { name: 'Create' }))
  expect(await screen.findByText('Cuts')).toBeInTheDocument()
  expect(b.datasets.tasks[0].wire).toMatchObject({ type: 'audio_segments', config: { tracks: ['voice', 'noise'] } })
})

it('follows an object through a video with keyframes', async () => {
  const user = userEvent.setup()
  const TRACKING: SeedTask = { dataset: 'bob/clips', name: 'Follow', type: 'video_tracking', labels: ['cup', 'hand'], createdBy: 'bob' }
  const b = await open('/datasets/bob/clips', [CLIPS], [TRACKING])
  b.router.navigate(`/datasets/bob/clips/annotate/${b.task('Follow').wire.id}`)
  await screen.findByLabelText('Video a.mp4')
  expect(screen.getByText('No object followed in this video yet.')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Add an object' }))
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled() // a track needs its label and a box
  await user.selectOptions(screen.getByLabelText('Label of track 1'), 'cup')
  await user.type(screen.getByLabelText('Time (s) 1.1'), '1')
  for (const [corner, value] of [['x1', '0.1'], ['y1', '0.2'], ['x2', '0.5'], ['y2', '0.6']]) await user.type(screen.getByLabelText(`${corner} 1.1`), value)
  await user.click(screen.getByRole('button', { name: 'Add a keyframe' }))
  await user.type(screen.getByLabelText('Time (s) 1.2'), '0.5') // out of order on purpose: the form sorts them
  for (const [corner, value] of [['x1', '0'], ['y1', '0'], ['x2', '0.4'], ['y2', '0.4']]) await user.type(screen.getByLabelText(`${corner} 1.2`), value)
  await user.click(screen.getAllByLabelText('Left the frame')[1])
  expect(screen.getByRole('button', { name: /Submit/ })).toBeEnabled() // the other keyframe is seen
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(b.task('Follow').answers.get('train/0')?.tracks).toMatchObject([
    { keyframes: [{ t: 0.5, box: [0, 0, 0.4, 0.4], outside: true }, { t: 1, box: [0.1, 0.2, 0.5, 0.6], outside: false }] },
  ]))
})

it('does not submit a track of a box that is not in the frame', async () => {
  const user = userEvent.setup()
  const TRACKING: SeedTask = { dataset: 'bob/clips', name: 'Follow', type: 'video_tracking', labels: ['cup'], createdBy: 'bob' }
  const b = await open('/datasets/bob/clips', [CLIPS], [TRACKING])
  b.router.navigate(`/datasets/bob/clips/annotate/${b.task('Follow').wire.id}`)
  await screen.findByLabelText('Video a.mp4')
  await user.click(screen.getByRole('button', { name: 'Add an object' }))
  await user.selectOptions(screen.getByLabelText('Label of track 1'), 'cup')
  await user.type(screen.getByLabelText('Time (s) 1.1'), '0')
  for (const [corner, value] of [['x1', '0.6'], ['y1', '0.2'], ['x2', '0.5'], ['y2', '0.6']]) await user.type(screen.getByLabelText(`${corner} 1.1`), value)
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled() // the first corner is after the second
})

it('starts from the stretches a model proposed, and says whether they were corrected', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/birds', [BIRDS], [SEGMENTS])
  const segments = b.task('Segments')
  const [bird] = segments.wire.labels
  const proposal = b.datasets.addProposal(b.datasets.addRun(segments.wire.id, { model: 'acme/ears', version: '1' }).id, 'train', 0, { regions: [{ start: 0.5, end: 1.5, track: 0, label_ids: [bird.id] }] }, 0.8)
  b.router.navigate(`/datasets/bob/birds/annotate/${segments.wire.id}`)
  expect(await screen.findByText(/acme\/ears/)).toBeInTheDocument()
  expect(await screen.findByLabelText('Start 1')).toHaveValue('0.5') // the form starts from the proposal
  await user.clear(screen.getByLabelText('End 1'))
  await user.type(screen.getByLabelText('End 1'), '2')
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(segments.answers.get('train/0')).toMatchObject({ origin: 'model_edited', proposal_id: proposal.id, regions: [{ start: 0.5, end: 2 }] }))
})

it('starts from the tracks a model proposed, and says whether they were corrected', async () => {
  const user = userEvent.setup()
  const TRACKING: SeedTask = { dataset: 'bob/clips', name: 'Follow', type: 'video_tracking', labels: ['cup'], createdBy: 'bob' }
  const b = await open('/datasets/bob/clips', [CLIPS], [TRACKING])
  const follow = b.task('Follow')
  const [cup] = follow.wire.labels
  const proposal = b.datasets.addProposal(b.datasets.addRun(follow.wire.id, { model: 'acme/tracker', version: '1' }).id, 'train', 0, { tracks: [{ label_id: cup.id, keyframes: [{ t: 0, box: [0.1, 0.1, 0.4, 0.4], outside: false }, { t: 1, box: [0.5, 0.5, 0.9, 0.9], outside: false }] }] }, 0.8)
  b.router.navigate(`/datasets/bob/clips/annotate/${follow.wire.id}`)
  expect(await screen.findByText(/acme\/tracker/)).toBeInTheDocument()
  expect(await screen.findByLabelText('x2 1.2')).toHaveValue('0.9') // the form starts from the proposal
  await user.clear(screen.getByLabelText('x2 1.2'))
  await user.type(screen.getByLabelText('x2 1.2'), '0.8')
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  await waitFor(() => expect(follow.answers.get('train/0')).toMatchObject({ origin: 'model_edited', proposal_id: proposal.id }))
})

it('starts from the stretches a model proposed on a series, counted in points', async () => {
  const user = userEvent.setup()
  const SPANS: SeedTask = { dataset: 'bob/stores', name: 'Spans', type: 'timeseries_segments', labels: ['odd'], createdBy: 'bob' }
  const b = await open('/datasets/bob/stores', [STORES], [SALES, SPANS])
  const spans = b.task('Spans')
  const [odd] = spans.wire.labels
  const proposal = b.datasets.addProposal(b.datasets.addRun(spans.wire.id, { model: 'acme/chronos', version: '1' }).id, 'train', 0, { regions: [{ start: 0, end: 1, track: 0, label_ids: [odd.id] }] }, 0.7)
  b.router.navigate(`/datasets/bob/stores/annotate/${spans.wire.id}`)
  expect(await screen.findByText(/acme\/chronos/)).toBeInTheDocument()
  expect(await screen.findByLabelText('Start 1')).toHaveValue('0')
  await user.click(screen.getByRole('button', { name: /Submit/ })) // as it is
  await waitFor(() => expect(spans.answers.get('train/0')).toMatchObject({ origin: 'model_accepted', proposal_id: proposal.id }))
})
