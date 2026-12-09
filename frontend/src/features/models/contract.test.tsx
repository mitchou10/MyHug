import { screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import { renderWithProviders } from '@/test/render'
import { ContractPanel } from './components/ContractPanel'
import type { Contract } from './types'

const CONTRACT: Contract = {
  input: [
    { name: 'text', kind: 'text', shape: null, columns: null, note: 'French' },
    { name: 'photo', kind: 'image', shape: [null, 224, 224, 3], columns: null, note: '' },
    { name: 'row', kind: 'table', shape: null, columns: [{ name: 'size', type: 'number' }], note: '' },
  ],
  output: { fields: [], task: 'classification', labels: ['pos', 'neg'], value: null },
  params: [{ name: 'threshold', type: 'number', default: 0.5, min: 0, max: 1, choices: [], description: 'Minimum confidence' }],
}

it('shows what a version takes, what it gives, what can be set and what it was made with', () => {
  renderWithProviders(<ContractPanel contract={CONTRACT} hyperparameters={{ lr: 0.00003, epochs: 4 }} />)
  const panel = screen.getByTestId('contract')
  expect(panel).toHaveTextContent('text: text')
  expect(panel).toHaveTextContent('photo: image [?, 224, 224, 3]')
  expect(panel).toHaveTextContent('size: number')
  expect(panel).toHaveTextContent('Task: classification')
  expect(panel).toHaveTextContent('Classes: pos, neg')
  expect(panel).toHaveTextContent('threshold: number = 0.5 [0, 1] · Minimum confidence')
  expect(panel).toHaveTextContent('lr = 0.00003, epochs = 4')
})

it('shows nothing for a version that said nothing', () => {
  renderWithProviders(<ContractPanel contract={null} hyperparameters={null} />)
  expect(screen.queryByTestId('contract')).not.toBeInTheDocument()
})
