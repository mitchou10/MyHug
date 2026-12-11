import { screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { renderWithProviders } from '@/test/render'
import { BuyMeACoffee } from './BuyMeACoffee'

const config = (body: unknown) => vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => body })))

it('links to the coffee page the deployment gives', async () => {
  config({ buyMeACoffee: 'hulk10' })
  renderWithProviders(<BuyMeACoffee />)
  expect(await screen.findByRole('link', { name: 'Buy me a coffee' })).toHaveAttribute('href', 'https://www.buymeacoffee.com/hulk10')
})

it('shows nothing when the deployment gives none', async () => {
  config({ buyMeACoffee: '' })
  renderWithProviders(<BuyMeACoffee />)
  await vi.waitFor(() => expect(fetch).toHaveBeenCalled())
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
})

it('shows nothing when the config cannot be read', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('down')))
  renderWithProviders(<BuyMeACoffee />)
  await vi.waitFor(() => expect(fetch).toHaveBeenCalled())
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
})
