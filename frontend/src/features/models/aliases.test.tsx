import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it } from 'vitest'
import type { SeedModel } from '@/test/fakeModelsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

const MINE: SeedModel = { owner: 'bob', name: 'sentiment', description: 'Mine.', can_edit: true }

beforeEach(() => localStorage.clear())

const version = (number: number) => ({
  number, status: 'ready', error: null, size_bytes: 4, message: '', servable: false, stands_on: 'code', code: null, provenance: null,
  label: null, contract: null, hyperparameters: null, trained_on: [], headline: null, created_by: 'u-0', created_by_username: 'bob',
  created_at: '2026-11-01T09:00:00Z', files: [],
}) as never

it('shows latest, lets the author point an alias to a version and move it, and keeps the history', async () => {
  const user = userEvent.setup()
  const backend = stubBackend(bob, undefined, { models: [MINE] })
  backend.models.models[0].versions.push(version(1), version(2))
  renderApp('/models/bob/sentiment')
  await user.click(await screen.findByRole('tab', { name: 'Versions' }))
  const panel = await screen.findByTestId('aliases')
  expect(panel).toHaveTextContent('latest→ v2')

  await user.type(screen.getByLabelText('alias (production…)'), 'production')
  await user.selectOptions(screen.getByLabelText('Version'), '1')
  await user.click(screen.getByRole('button', { name: 'Point' }))
  expect(await screen.findByText('→ v1')).toBeInTheDocument()
  expect(backend.models.models[0].aliases).toEqual({ production: 1 })

  await user.type(screen.getByLabelText('alias (production…)'), 'production')
  await user.selectOptions(screen.getByLabelText('Version'), '2')
  await user.click(screen.getByRole('button', { name: 'Point' }))
  await user.click(await screen.findByText('History of the moves'))
  expect(await screen.findByText('from v1 to v2')).toBeInTheDocument()
  expect(screen.getByText(/from v— to v1/)).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Remove production' }))
  expect(await screen.findByText(/removed \(was v2\)/)).toBeInTheDocument()
})
