import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it } from 'vitest'
import type { SeedModel } from '@/test/fakeModelsApi'
import { ada, bob, renderApp, stubBackend } from '@/test/render'

beforeEach(() => localStorage.clear())

const CONTRACT = {
  input: [{ name: 'text', kind: 'text', shape: null, columns: null, note: 'French' }, { name: 'size', kind: 'number', shape: null, columns: null, note: '' }],
  output: { fields: [], task: 'classification', labels: ['pos', 'neg'], value: null },
  params: [{ name: 'threshold', type: 'number', default: 0.5, min: 0, max: 1, choices: [], description: 'Minimum confidence' }],
}

const version = (number: number, changes: Record<string, unknown> = {}) => ({
  number, status: 'ready', error: null, size_bytes: 4, message: '', servable: false, stands_on: 'served', code: null, provenance: null,
  label: null, contract: CONTRACT, hyperparameters: null, trained_on: [], headline: null, created_by: 'u-0', created_by_username: 'ada',
  created_at: '2026-11-01T09:00:00Z', files: [], ...changes,
}) as never

const MOOD: SeedModel = { owner: 'ada', name: 'mood', description: 'Mood.' }

/** A model with versions 1 and 2, and a program that serves them. */
function setup(user: typeof ada | typeof bob = bob, seed: SeedModel = MOOD, runtime: Record<string, unknown> = {}) {
  const backend = stubBackend(user, undefined, { models: [seed] })
  backend.models.models[0].versions.push(version(1), version(2))
  backend.models.addRuntime('ada/mood', { name: 'gpu-1', serves: [1, 2], hardware: { kind: 'gpu', gpus: 1, memory_gb: 64, gpu_memory_gb: 24 }, code_version: '0.3', calls: 7, max_calls: 4, ...runtime })
  return backend
}

// ---- the list

it('says online or offline on the cards of the models that have a program, and nothing on the others', async () => {
  const backend = stubBackend(bob, undefined, { models: [MOOD, { owner: 'ada', name: 'quiet', description: 'No program.' }, { owner: 'ada', name: 'gone', description: 'Left.' }] })
  backend.models.addRuntime('ada/mood', { name: 'gpu-1', serves: [1] })
  backend.models.addRuntime('ada/gone', { name: 'old', serves: [1], online: false })
  renderApp('/models')
  const cards = await screen.findAllByRole('link', { name: /ada\// })
  const card = (name: string) => cards.find((c) => c.textContent?.includes(`ada/${name}`))!
  expect(within(card('mood')).getByTestId('presence')).toHaveTextContent('Online')
  expect(within(card('gone')).getByTestId('presence')).toHaveTextContent('Offline')
  expect(within(card('quiet')).queryByTestId('presence')).not.toBeInTheDocument()
})

it('lists only the models a program serves now when asked', async () => {
  const user = userEvent.setup()
  const backend = stubBackend(bob, undefined, { models: [MOOD, { owner: 'ada', name: 'quiet', description: 'No program.' }] })
  backend.models.addRuntime('ada/mood', { name: 'gpu-1', serves: [1] })
  renderApp('/models')
  expect(await screen.findByText('ada/quiet')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Online now' }))
  expect(await screen.findByText('ada/mood')).toBeInTheDocument()
  expect(screen.queryByText('ada/quiet')).not.toBeInTheDocument()
})

// ---- the programs of a model

it('lists the programs: what they serve, since when, and what they declared only to the people who edit', async () => {
  setup(ada)
  renderApp('/models/ada/mood')
  const row = await screen.findByTestId('runtime-gpu-1')
  expect(row).toHaveTextContent('serves v1, v2')
  expect(row).toHaveTextContent('GPU · 1 GPU · 24 GB')
  expect(row).toHaveTextContent('code 0.3')
  expect(row).toHaveTextContent('7 calls taken')
  expect(screen.getByTestId('runtimes')).toHaveTextContent('the platform checks none of it')
})

it('shows a person who cannot edit the program and what it serves, not what it runs on', async () => {
  setup(bob)
  renderApp('/models/ada/mood')
  const row = await screen.findByTestId('runtime-gpu-1')
  expect(row).toHaveTextContent('serves v1, v2')
  expect(row).not.toHaveTextContent('GPU')
  expect(row).not.toHaveTextContent('calls taken')
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
})

it('lets an editor allow the programs of other people, with the warning, and says so to everybody else', async () => {
  const user = userEvent.setup()
  const backend = setup(ada)
  renderApp('/models/ada/mood')
  const box = await screen.findByRole('checkbox', { name: /Let programs run by other people serve this model/ })
  expect(screen.getByText(/The inputs of the calls go to the person who runs the program/)).toBeInTheDocument()
  expect(box).not.toBeChecked()
  await user.click(box)
  expect(await screen.findByRole('checkbox', { name: /Let programs run by other people/ })).toBeChecked()
  expect(backend.models.models[0].model.allow_external_runtimes).toBe(true)
})

it('tells a reader that programs of other people may serve the model', async () => {
  setup(bob, { ...MOOD, allow_external_runtimes: true })
  renderApp('/models/ada/mood')
  expect(await screen.findByText(/inputs of the calls go to them/)).toBeInTheDocument()
})

// ---- the versions

it('says what each version stands on and which program serves it now', async () => {
  const user = userEvent.setup()
  const backend = setup(bob)
  backend.models.models[0].versions[0] = version(1, { stands_on: 'weights' })
  renderApp('/models/ada/mood')
  await user.click(await screen.findByRole('tab', { name: 'Versions' }))
  expect(await screen.findByTestId('stands-on-1')).toHaveTextContent('files')
  expect(screen.getByTestId('stands-on-2')).toHaveTextContent('served only')
  expect(await screen.findByTestId('served-2')).toHaveTextContent('served by gpu-1')
})

// ---- try it, through the queue

it('waits for a program, then shows the answer with the version that gave it and the time it took', async () => {
  const user = userEvent.setup()
  const backend = setup(bob)
  renderApp('/models/ada/mood?tab=try')
  await user.type(await screen.findByLabelText(/^text/), 'tres bien')
  await user.type(screen.getByLabelText(/^size/), '3')
  await user.click(screen.getByRole('button', { name: 'Run' }))
  expect(await screen.findByTestId('call-state')).toHaveTextContent('Waiting for a program to take it')
  expect(backend.models.predicted).toEqual([{ input: { text: 'tres bien', size: 3 }, params: undefined, version: 2 }])
  const [call] = backend.models.callsOf('ada/mood')
  backend.models.moveCall('ada/mood', call.id, { status: 'running' })
  expect(await screen.findByText('A program is answering…', {}, { timeout: 4000 })).toBeInTheDocument()
  backend.models.moveCall('ada/mood', call.id, { status: 'done', output: 'pos', took_ms: 420, version: 2 })
  expect(await screen.findByText('pos', {}, { timeout: 4000 })).toBeInTheDocument()
  expect(screen.getByText(/Answered in 420 ms\. By v2\./)).toBeInTheDocument()
})

it('sends the settings that were set, and the version that was chosen', async () => {
  const user = userEvent.setup()
  const backend = setup(bob)
  renderApp('/models/ada/mood?tab=try')
  await user.selectOptions(await screen.findByLabelText('Version'), '1')
  await user.type(screen.getByLabelText(/^text/), 'x')
  await user.type(screen.getByLabelText(/^size/), '1')
  await user.type(screen.getByLabelText('threshold'), '0.8')
  await user.click(screen.getByRole('button', { name: 'Run' }))
  await screen.findByTestId('call-state')
  expect(backend.models.predicted).toEqual([{ input: { text: 'x', size: 1 }, params: { threshold: 0.8 }, version: 1 }])
})

it('says why a call failed', async () => {
  const user = userEvent.setup()
  const backend = setup(bob)
  renderApp('/models/ada/mood?tab=try')
  await user.type(await screen.findByLabelText(/^text/), 'x')
  await user.type(screen.getByLabelText(/^size/), '1')
  await user.click(screen.getByRole('button', { name: 'Run' }))
  await screen.findByTestId('call-state')
  backend.models.moveCall('ada/mood', backend.models.callsOf('ada/mood')[0].id, { status: 'failed', error: 'RuntimeError: no luck' })
  expect(await screen.findByRole('alert', {}, { timeout: 4000 })).toHaveTextContent('The call failed: RuntimeError: no luck')
})

it('does not send what is not a number where the contract wants one', async () => {
  const user = userEvent.setup()
  const backend = setup(bob)
  renderApp('/models/ada/mood?tab=try')
  await user.type(await screen.findByLabelText(/^text/), 'x')
  expect(screen.getByRole('button', { name: 'Run' })).toBeDisabled() // the number is not given yet
  await user.type(screen.getByLabelText(/^size/), '1')
  await user.click(screen.getByRole('button', { name: 'Run' }))
  await screen.findByTestId('call-state')
  expect(backend.models.predicted).toHaveLength(1)
})

it('says a model is offline and does not queue anything', async () => {
  const backend = stubBackend(bob, undefined, { models: [MOOD] })
  backend.models.addRuntime('ada/mood', { name: 'gpu-1', serves: [1], online: false })
  renderApp('/models/ada/mood?tab=try')
  expect(await screen.findByTestId('offline-notice')).toHaveTextContent('No program that serves this model is there right now')
  expect(screen.queryByRole('button', { name: 'Run' })).not.toBeInTheDocument()
  expect(backend.models.predicted).toEqual([])
})
