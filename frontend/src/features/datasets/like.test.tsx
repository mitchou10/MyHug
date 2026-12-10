import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset } from '@/test/fakeDatasetsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

const REVIEWS: SeedDataset = { owner: 'lab', name: 'reviews', description: 'Movie reviews.', likes: 41, columns: ['text', 'label'], splits: { train: [['Great film', 'p']] } }

it('likes and unlikes a dataset, the count coming from the server', async () => {
  const user = userEvent.setup()
  stubBackend(bob, undefined, { datasets: [REVIEWS], tasks: [] })
  renderApp('/datasets/lab/reviews')
  await user.click(await screen.findByRole('button', { pressed: false, name: '41' }))
  const liked = await screen.findByRole('button', { pressed: true, name: '42' })
  await user.click(liked)
  expect(await screen.findByRole('button', { pressed: false, name: '41' })).toBeInTheDocument()
})
