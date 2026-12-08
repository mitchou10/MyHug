import { screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import { ada, renderWithProviders, stubBackend } from '@/test/render'
import { SettingsPage } from './SettingsPage'

it('shows the version of the frontend and the one the backend reports in the profile', async () => {
  stubBackend(ada, (url) => (url === '/api/me/profile' ? { avatar_version: null, backend_version: '1.2.3' } : {}))
  renderWithProviders(<SettingsPage />)

  expect(await screen.findByText('1.2.3')).toBeInTheDocument()
  expect(screen.getByText('Backend version')).toBeInTheDocument()
  expect(screen.getByText('Frontend version')).toBeInTheDocument()
  expect(screen.getByText(__APP_VERSION__)).toBeInTheDocument()
})

it('shows a dash for the backend while it has not answered', async () => {
  stubBackend(ada, (url) => (url === '/api/me/profile' ? { status: 500 } : {}))
  renderWithProviders(<SettingsPage />)

  expect(await screen.findByText('Backend version')).toBeInTheDocument()
  expect(screen.getByText('-', { selector: 'dd' })).toBeInTheDocument()
})
