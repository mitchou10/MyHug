import { screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { renderWithProviders } from '@/test/render'
import { ContactPage } from './ContactPage'

const config = (body: unknown) => vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => body })))

it('opens the address the deployment gives', async () => {
  config({ contactUrl: 'https://www.linkedin.com/in/someone' })
  renderWithProviders(<ContactPage />)
  expect(await screen.findByRole('link', { name: /Get in touch/ })).toHaveAttribute('href', 'https://www.linkedin.com/in/someone')
})

it('says so when there is no address', async () => {
  config({})
  renderWithProviders(<ContactPage />)
  expect(await screen.findByText('No contact address has been set up.')).toBeInTheDocument()
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
})
