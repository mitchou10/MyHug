import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset, SeedTask } from '@/test/fakeDatasetsApi'
import { bob, renderApp, Reply, stubBackend } from '@/test/render'

const REVIEWS: SeedDataset = {
  owner: 'bob', name: 'reviews', description: 'Movie reviews.', columns: ['text', 'label'],
  splits: { train: [['Great film', 'p'], ['Bad film', 'n']] },
}
const SENTIMENT: SeedTask = { dataset: 'bob/reviews', name: 'Sentiment', labels: ['positive', 'negative'], createdBy: 'bob' }
const TRAINED = { model: 'lab/mood', version: 2, label: null, description: '', tasks: ['classification'], dataset_version: 1, split: 'train', task: 'classification', annotation: 'Sentiment', rows: 2, role: 'train', created_at: '2026-12-01T10:00:00Z' }

it('lists, on the annotation, the models trained on its answers', async () => {
  const user = userEvent.setup()
  const asked: string[] = []
  const backend = stubBackend(bob, undefined, { datasets: [REVIEWS], tasks: [SENTIMENT] })
  backend.datasets.intercept = (url) => {
    if (!url.startsWith('/api/datasets/bob/reviews/models')) return undefined
    asked.push(url)
    return new Reply(200, url.includes('annotation=Sentiment') ? [TRAINED] : [])
  }
  renderApp('/datasets/bob/reviews')
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  const card = (await screen.findByText('Sentiment')).closest('[data-slot="card"]') as HTMLElement
  const section = await within(card).findByTestId('models-trained-on')
  expect(within(section).getByText('Models trained on this annotation')).toBeInTheDocument()
  expect(within(section).getByRole('link', { name: 'lab/mood' })).toHaveAttribute('href', '/models/lab/mood')
  expect(asked.some((u) => u.includes('annotation=Sentiment'))).toBe(true)
})
