import { screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import { bob, renderApp, stubBackend } from '@/test/render'

it('welcomes the person and offers a card for each page, with what it is for', async () => {
  stubBackend(bob)
  renderApp('/app')
  expect(await screen.findByRole('heading', { name: /Welcome/ })).toBeInTheDocument()
  const main = (await screen.findByRole('heading', { name: /Welcome/ })).parentElement!
  for (const [name, to] of [['Datasets', '/datasets'], ['Annotations', '/annotations'], ['Models', '/models'], ['Collections', '/collections'], ['Access tokens', '/tokens']]) {
    const card = within(main).getByRole('link', { name: new RegExp(name) })
    expect(card).toHaveAttribute('href', to)
  }
  expect(within(main).getByText(/Every annotation task of the datasets you can see/)).toBeInTheDocument()
})
