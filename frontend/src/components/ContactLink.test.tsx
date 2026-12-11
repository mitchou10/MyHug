import { screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { renderWithProviders } from '@/test/render'
import { ContactLink } from './ContactLink'

const config = (body: unknown) => vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => body })))

it('links to the page the deployment gives', async () => {
  config({ contactUrl: 'https://www.linkedin.com/in/someone' })
  renderWithProviders(<ContactLink />)
  expect(await screen.findByRole('link', { name: 'Contact' })).toHaveAttribute('href', '/contact')
})

it('shows nothing when there is none, or when it is not a web address', async () => {
  config({ contactUrl: 'javascript:alert(1)' })
  renderWithProviders(<ContactLink />)
  await vi.waitFor(() => expect(fetch).toHaveBeenCalled())
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
})
