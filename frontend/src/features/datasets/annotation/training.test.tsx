import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { ProvenancePanel } from '@/features/models/components/ProvenancePanel'
import type { SeedDataset, SeedTask } from '@/test/fakeDatasetsApi'
import { bob, renderApp, renderWithProviders, stubBackend } from '@/test/render'
import type { ApiTraining } from './api/trainings'
import { curveOf, polyline, trainingSecondsLeft } from './training'

const REVIEWS: SeedDataset = {
  owner: 'bob', name: 'reviews', description: 'Movie reviews.', columns: ['text', 'label'],
  splits: { train: [['Great film', 'p'], ['Bad film', 'n'], ['So-so film', 'm']], test: [['Fine', 'p']] },
}
const SENTIMENT: SeedTask = { dataset: 'bob/reviews', name: 'Sentiment', labels: ['positive', 'negative'], createdBy: 'bob' }
const EPOCHS = { name: 'epochs', type: 'integer', default: 5, min: 1, max: 100, choices: [], description: 'Passes over the rows' }

async function open() {
  const backend = stubBackend(bob, undefined, { datasets: [REVIEWS], tasks: [SENTIMENT] })
  renderApp('/datasets/bob/reviews')
  await screen.findByRole('button', { name: 'Open the user menu' })
  return { ...backend, task: backend.datasets.tasks[0] }
}
async function dialog(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  const card = (await screen.findByText('Sentiment')).closest('[data-slot="card"]') as HTMLElement
  await user.click(within(card).getByRole('button', { name: 'Train a model' }))
  return screen.findByRole('dialog')
}
const job = (changes: Record<string, unknown> = {}) => ({ trainer: 'bob/tfidf', ...changes }) as never

it('lists the trainers that train the task, shows what they run on and who is there, and chooses only one that is', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addTrainer({ owner: 'bob', name: 'tfidf', version: '1.2', params: [EPOCHS] })
  b.datasets.addTrainer({ owner: 'bob', name: 'big', gpus: 2, maxJobs: 3 })
  b.datasets.addTrainer({ owner: 'bob', name: 'asleep', online: false })
  b.datasets.addTrainer({ owner: 'bob', name: 'entities', taskTypes: ['ner'] }) // not for this task
  const d = await dialog(user)
  expect(await within(d).findByText('bob/tfidf')).toBeInTheDocument()
  expect(within(d).queryByText('bob/entities')).not.toBeInTheDocument()
  expect(within(d).getByText(/2 GPU, 24 GB each/)).toBeInTheDocument()
  expect(within(d).getByText(/3 job\(s\) at once/)).toBeInTheDocument()
  expect(within(d).getByText('Offline')).toBeInTheDocument()
  expect(within(d).getByRole('radio', { name: 'bob/asleep' })).toBeDisabled()
  expect(within(d).queryByRole('button', { name: 'Start training' })).not.toBeInTheDocument() // nobody chosen yet
})

it('does not give the answers to a trainer somebody else runs until the owner of the dataset allows it', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addTrainer({ owner: 'carol', name: 'tfidf' })
  const d = await dialog(user)
  expect(await within(d).findByText(/do not go to a trainer that bob does not run/)).toBeInTheDocument()
  expect(within(d).getByRole('radio', { name: 'carol/tfidf' })).toBeDisabled()
  await user.click(within(d).getByLabelText(/Let trainers run by others read this dataset and its answers/))
  await waitFor(() => expect(within(d).getByRole('radio', { name: 'carol/tfidf' })).toBeEnabled())
  expect(within(d).queryByText(/do not go to a trainer that bob does not run/)).not.toBeInTheDocument()
})

it('says how to start a trainer when none is there', async () => {
  const user = userEvent.setup()
  await open()
  const d = await dialog(user)
  expect(await within(d).findByText(/No trainer for classification is registered yet/)).toBeInTheDocument()
  expect(within(d).getByRole('link', { name: 'How to write and start one' })).toHaveAttribute('href', expect.stringContaining('sdk/README.md#writing-a-trainer'))
})

it('shows the numbers before the launch, then gives the job to the trainer with its hyperparameters and the way rows are held out', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addTrainer({ owner: 'bob', name: 'tfidf', params: [EPOCHS] })
  const d = await dialog(user)
  await user.click(await within(d).findByRole('radio', { name: 'bob/tfidf' }))
  expect(within(d).getByLabelText(/epochs/)).toHaveValue(5) // the default it declares
  expect(await within(d).findByText('6 rows to train on, 2 held out to score.')).toBeInTheDocument() // before the launch
  expect(within(d).getByText('positive: 3 · negative: 3')).toBeInTheDocument()
  expect(within(d).getByText(/answers of the held-out rows are never given/)).toBeInTheDocument()

  await user.selectOptions(within(d).getByLabelText('Rows held out to score'), 'fraction')
  await user.clear(within(d).getByLabelText('Percent'))
  await user.type(within(d).getByLabelText('Percent'), '30')
  await within(d).findByText('6 rows to train on, 2 held out to score.')
  expect(b.datasets.planCalls.at(-1)).toEqual({ fraction: 0.3, seed: 0 }) // the numbers follow the way it is held out

  await user.clear(within(d).getByLabelText(/epochs/))
  await user.type(within(d).getByLabelText(/epochs/), '8')
  await user.type(within(d).getByLabelText('Model name (optional)'), 'sentiment-fr')
  await user.click(within(d).getByRole('button', { name: 'Start training' }))
  const card = await within(d).findByTestId('training')
  expect(within(card).getByText('bob/tfidf')).toBeInTheDocument()
  expect(within(card).getByText('waiting')).toBeInTheDocument()
  expect(b.datasets.trainings[0]).toMatchObject({ trainer: 'bob/tfidf', params: { epochs: 8 }, holdout: { fraction: 0.3, seed: 0 }, model: 'ada/sentiment-fr' })
})

it('does not launch while the plan says why it would be refused', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addTrainer({ owner: 'bob', name: 'tfidf' })
  b.datasets.plan = { ...b.datasets.plan, train_rows: 4, held_out_rows: 0, too_few: ['negative'], problems: ['There are 0 rows held out: at least 5 are needed to score'] }
  const d = await dialog(user)
  await user.click(await within(d).findByRole('radio', { name: 'bob/tfidf' }))
  expect(await within(d).findByText(/at least 5 are needed to score/)).toBeInTheDocument()
  expect(within(d).getByText('Too few examples to train on: negative.')).toBeInTheDocument()
  expect(within(d).getByRole('button', { name: 'Start training' })).toBeDisabled()
})

it('follows a job: where it is, what the trainer reports as declared by it, its curve, its log, and stops it', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addTraining(b.task.wire.id, job({
    step: 'epoch 2/4', progress: 0.5, started_at: new Date(Date.now() - 100_000).toISOString(), declared_metrics: { loss: 0.31 },
    history: [{ at: 'a', step: 'epoch 1/4', metrics: { loss: 0.9 } }, { at: 'b', step: 'epoch 2/4', metrics: { loss: 0.31 } }], logs: ['loaded 6 rows', 'epoch 2 done'],
  }))
  const d = await dialog(user)
  const card = await within(d).findByTestId('training')
  expect(within(card).getByText('training')).toBeInTheDocument()
  expect(within(card).getByText(/epoch 2\/4 · 50 %/)).toBeInTheDocument()
  expect(within(card).getByText(/2 min left/)).toBeInTheDocument() // told from the pace
  expect(within(card).getByText('declared by the trainer')).toBeInTheDocument()
  expect(within(card).getByText('loss 0.310')).toBeInTheDocument()
  expect(within(card).getByTestId('curve')).toBeInTheDocument()
  await user.click(within(card).getByText(/Last lines of its log/))
  expect(within(card).getByText(/epoch 2 done/)).toBeInTheDocument()
  await user.click(within(card).getByRole('button', { name: 'Stop' }))
  expect(await within(d).findByText('stopped')).toBeInTheDocument()
})

it('tells on the job that its trainer stopped answering', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addTraining(b.task.wire.id, job({ trainer_online: false }))
  const d = await dialog(user)
  expect(await within(d).findByRole('alert')).toHaveTextContent('bob/tfidf is not answering any more')
})

it('links a job that is done to the version it made and to the evaluation the platform computed', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addTraining(b.task.wire.id, job({ status: 'done', version: 3, evaluation: 'e1', trainer_online: null }))
  b.datasets.addTraining(b.task.wire.id, job({ status: 'done', version: 1, evaluation: null, trainer_online: null }))
  const d = await dialog(user)
  const [unscored, scored] = await within(d).findAllByTestId('training')
  expect(within(scored).getByRole('link', { name: 'ada/reviews-sentiment · version 3' })).toHaveAttribute('href', '/models/ada/reviews-sentiment?tab=versions')
  expect(within(scored).getByRole('link', { name: 'Evaluation of the version' })).toHaveAttribute('href', '/models/ada/reviews-sentiment?tab=eval')
  expect(within(scored).getByText('computed by the platform on the held-out rows')).toBeInTheDocument()
  expect(within(unscored).getByText(/Not scored/)).toBeInTheDocument()
})

it('proposes the rest with the version a training made, when its program serves it, and tells what people decided of it', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addPreannotator({ owner: 'bob', name: 'tfidf', taskTypes: ['classification'] })
  b.datasets.addTraining(b.task.wire.id, job({ status: 'done', version: 3, model: 'bob/reviews-sentiment', evaluation: 'e1', trainer_online: null }))
  b.task.decisions.push(
    { proposal_id: 'p1', run_id: 'r', annotator: 'bob', confidence: 0.9, outcome: 'accepted', model: 'bob/reviews-sentiment', version: '3', edit_score: null, decision_ms: 900 },
    { proposal_id: 'p2', run_id: 'r', annotator: 'bob', confidence: 0.8, outcome: 'rejected', model: 'bob/reviews-sentiment', version: '3', edit_score: null, decision_ms: 900 },
  )
  const d = await dialog(user)
  const card = await within(d).findByTestId('training')
  expect(await within(card).findByTestId('decided')).toHaveTextContent('2 decided, 50 % kept, 0 % corrected, 50 % rejected')
  const button = within(card).getByRole('button', { name: 'Pre-annotate the rest with this model' })
  await waitFor(() => expect(button).toBeEnabled())
  await user.click(button)
  expect(await within(card).findByText(/nothing counts before somebody decides/)).toBeInTheDocument()
  // the statistics tell it by the model that was trained and its version
  expect(b.task.runs[0]).toMatchObject({ model: 'bob/reviews-sentiment', version: '3', preannotator: 'bob/tfidf' })
})

it('says why a trained version cannot propose when its program is not there or does not serve models', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addPreannotator({ owner: 'bob', name: 'tfidf', taskTypes: ['classification'], online: false })
  b.datasets.addTraining(b.task.wire.id, job({ status: 'done', version: 3, trainer_online: null }))
  const d = await dialog(user)
  const card = await within(d).findByTestId('training')
  expect(await within(card).findByText(/bob\/tfidf is not there/)).toBeInTheDocument()
  expect(within(card).getByRole('button', { name: 'Pre-annotate the rest with this model' })).toBeDisabled()
})

it('does not propose to train again before enough rows were answered', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addTraining(b.task.wire.id, job({ status: 'done', version: 1, retrain_after: 2, new_answers: 1, trainer_online: null }))
  const d = await dialog(user)
  await within(d).findByTestId('training')
  expect(within(d).queryByTestId('retrain')).not.toBeInTheDocument()
})

it('asks for a new training from the settings of the last one, scored on its held-out rows', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addTrainer({ owner: 'bob', name: 'tfidf' })
  const old = b.datasets.addTraining(b.task.wire.id, job({ status: 'done', version: 1, model: 'ada/reviews-sentiment', params: { epochs: 8 }, retrain_after: 2, new_answers: 3, trainer_online: null }))
  const d = await dialog(user)
  const banner = await within(d).findByTestId('retrain')
  expect(banner).toHaveTextContent('3 rows were answered since: train again?')
  await user.click(within(banner).getByRole('button', { name: 'Train again' }))
  await waitFor(() => expect(b.datasets.trainings).toHaveLength(2))
  expect(b.datasets.trainings[0]).toMatchObject({ trainer: 'bob/tfidf', params: { epochs: 8 }, holdout: { same_as: old.id }, retrain_after: 2, model: 'ada/reviews-sentiment' })
})

it('asks when to propose a new training from the form', async () => {
  const user = userEvent.setup()
  const b = await open()
  b.datasets.addTrainer({ owner: 'bob', name: 'tfidf' })
  const d = await dialog(user)
  await user.click(await within(d).findByRole('radio', { name: 'bob/tfidf' }))
  await user.type(within(d).getByLabelText('Propose again after (new answers)'), '25')
  await within(d).findByText('6 rows to train on, 2 held out to score.')
  await user.click(within(d).getByRole('button', { name: 'Start training' }))
  await within(d).findByTestId('training')
  expect(b.datasets.trainings[0]).toMatchObject({ retrain_after: 25 })
})

it('tells the time left and draws the curve from what was reported', () => {
  const now = Date.parse('2026-12-09T10:10:00Z')
  const base = { status: 'running', startedAt: '2026-12-09T10:00:00Z', progress: 0.25, history: [] } as unknown as ApiTraining
  expect(trainingSecondsLeft(base, now)).toBe(1800) // a quarter in ten minutes: thirty to go
  expect(trainingSecondsLeft({ ...base, progress: null }, now)).toBeNull()
  expect(trainingSecondsLeft({ ...base, status: 'done' }, now)).toBeNull()
  const history: ApiTraining['history'] = [{ at: '', step: '', metrics: { acc: 0.5 } }, { at: '', step: '', metrics: { acc: 0.6, loss: 1 } }, { at: '', step: '', metrics: { acc: 0.7, loss: 0.5 } }]
  expect(curveOf({ ...base, history })).toEqual({ name: 'loss', values: [1, 0.5] }) // the loss first
  expect(curveOf({ ...base, history: history.slice(0, 1) })).toBeNull() // one point is not a curve
  expect(polyline([0, 1], 10, 10, 0)).toBe('0.0,10.0 10.0,0.0')
})

it('shows where a version comes from, and that its time and energy are declared', () => {
  renderWithProviders(
    <ProvenancePanel provenance={{
      trainingJob: 'job-1', dataset: 'bob/reviews', datasetVersion: 2, task: 'classification', trainRows: 6, heldOutRows: 2, holdout: { fraction: 0.2, seed: 7 }, params: { epochs: 8 },
      trainer: 'bob/tfidf', trainerVersion: '1.2',
      declared: { seconds: 125, energyKwh: 0.3, hardware: { device: 'gpu', cpu: null, cpuCores: null, ramGb: null, gpus: [{ name: 'A100', memoryGb: 40 }], os: null, runtime: null }, metrics: {} },
    }} />,
  )
  expect(screen.getByRole('link', { name: 'bob/reviews' })).toHaveAttribute('href', '/datasets/bob/reviews')
  expect(screen.getByText(/6 to train on, 2 held out · held out: 20 % \(seed 7\)/)).toBeInTheDocument()
  expect(screen.getByText('epochs = 8')).toBeInTheDocument()
  expect(screen.getByText('declared')).toBeInTheDocument()
  expect(screen.getByText(/trained for 2 min — GPU · A100 — 0\.300 kWh/)).toBeInTheDocument()
})
