import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { expect, it } from 'vitest'
import { AuthProvider } from '@/auth/AuthProvider'
import { ada, Reply, stubBackend, testQueryClient } from '@/test/render'
import { DatasetDetailPage } from './pages/DatasetDetailPage'

const file = (path: string, size_bytes: number, rows: number | null = null) => ({ path, size_bytes, sha256: null, content_type: 'text/csv', split: null, rows, columnar: false })

function open() {
  const backend = stubBackend(ada, undefined, { datasets: [{ owner: 'ada', name: 'sales', modality: 'tabular', columns: ['a'], splits: { train: [[1]] } }] })
  backend.datasets.intercept = (url) => (url === '/api/datasets/ada/sales/files' ? new Reply(200, [file('data/train.csv', 2 * 1024 ** 2, 1), file('README.md', 512)]) : undefined)
  render(
    <QueryClientProvider client={testQueryClient()}>
      <AuthProvider>
        <MemoryRouter initialEntries={['/datasets/ada/sales']}>
          <Routes><Route path="/datasets/:owner/:name" element={<DatasetDetailPage />} /></Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  )
}

it('lists the real files of a dataset of the API, each one a link that downloads it, and the Download button leads there', async () => {
  open()
  await userEvent.click(await screen.findByRole('button', { name: /^(Download|Télécharger)$/ }))
  const panel = await screen.findByRole('tabpanel')
  const links = await within(panel).findAllByRole('link')
  expect(links.map((l) => l.getAttribute('href'))).toEqual(['/api/datasets/ada/sales/files/data/train.csv', '/api/datasets/ada/sales/files/README.md'])
  expect(panel.textContent).toContain('data/train.csv')
  expect(panel.textContent).toContain('2 MB')
})
