import { screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import { renderWithProviders } from '@/test/render'
import { TrainedOnPanel } from './components/TrainedOnPanel'
import type { TrainedOn } from './types'

const LINKS: TrainedOn[] = [
  { dataset: 'ada/movie-reviews', private: false, version: 2, split: 'train', task: 'classification', annotation: 'sentiment', rows: 120, role: 'train' },
  { dataset: null, private: true, version: 1, split: null, task: null, annotation: null, rows: 5, role: 'fine-tune' },
]

it('names the datasets a version was trained on, and a private one only as private', () => {
  renderWithProviders(<TrainedOnPanel links={LINKS} />)
  expect(screen.getByRole('link', { name: 'ada/movie-reviews' })).toHaveAttribute('href', '/datasets/ada/movie-reviews')
  expect(screen.getByText('v2')).toBeInTheDocument()
  expect(screen.getByText('Annotation: sentiment')).toBeInTheDocument() // the answers it learnt from
  expect(screen.getByText('a private dataset')).toBeInTheDocument()
  expect(screen.getAllByRole('link')).toHaveLength(1)
})

it('shows nothing for a version that says nothing', () => {
  renderWithProviders(<TrainedOnPanel links={[]} />)
  expect(screen.queryByTestId('trained-on')).toBeNull()
})
