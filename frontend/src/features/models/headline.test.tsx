import { screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import { renderWithProviders } from '@/test/render'
import { HeadlineLine } from './components/HeadlineLine'

it('shows the metric that stands for a version, and says when it was only declared', () => {
  renderWithProviders(<HeadlineLine headline={{ evaluation: 'e1', metric: 'accuracy', value: 0.9123, task: 'classification', source: 'declared' }} />)
  expect(screen.getByText('0.912')).toBeInTheDocument()
  expect(screen.getByText('Declared')).toBeInTheDocument()
})

it('does not say declared for a computed one', () => {
  renderWithProviders(<HeadlineLine headline={{ evaluation: 'e1', metric: 'f1', value: 0.5, task: 'classification', source: 'predictions' }} />)
  expect(screen.queryByText('Declared')).toBeNull()
  expect(screen.getByText('Predictions sent')).toBeInTheDocument()
})
