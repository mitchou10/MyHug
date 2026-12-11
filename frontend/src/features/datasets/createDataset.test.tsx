import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { ada, renderApp, stubBackend } from '@/test/render'

it('explains how to make a dataset, with a token, curl and the SDK, instead of a form', async () => {
  const user = userEvent.setup()
  stubBackend(ada)
  renderApp('/datasets')
  await user.click(await screen.findByRole('button', { name: 'New dataset' }))
  const dialog = await screen.findByRole('dialog')
  expect(within(dialog).getByRole('link', { name: 'Open the access tokens' })).toHaveAttribute('href', '/tokens')
  expect(within(dialog).getByText(/curl -X POST .*\/api\/datasets/)).toBeInTheDocument()
  expect(within(dialog).getByText(/client\.datasets\.create\("my-dataset"/)).toBeInTheDocument()
})
