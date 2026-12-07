import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it } from 'vitest'
import { AuthProvider } from '@/auth/AuthProvider'
import { ada, stubBackend, testQueryClient } from '@/test/render'
import { AnnotationRoute } from './annotation/AnnotationRoute'
import { getState } from './annotation/store'
import { DATASETS } from './mockData'
import { DatasetDetailPage } from './pages/DatasetDetailPage'
import { DatasetsPage } from './pages/DatasetsPage'

/**
 * Every screen must at least draw: a crash on one of them leaves a blank page. The simulated datasets (the annotation of
 * images, sounds, videos and series still runs on them) are reached through the 404 of the API, as in the app.
 */
function at(path: string) {
  stubBackend(ada)
  return render(
    <QueryClientProvider client={testQueryClient()}>
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/datasets" element={<DatasetsPage />} />
            <Route path="/datasets/:owner/:name" element={<DatasetDetailPage />} />
            <Route path="/datasets/:owner/:name/annotate/:projectId" element={<AnnotationRoute />} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  )
}

const drawn = async (path: string) => {
  const { container } = at(path)
  await waitFor(() => expect(container.textContent?.length).toBeGreaterThan(50))
}

describe('datasets screens', () => {
  it('says so when the API has no dataset', async () => {
    at('/datasets')
    expect(await screen.findByText('No dataset matches your search.')).toBeTruthy()
  })

  it.each(DATASETS.map((d) => [d.owner + '/' + d.name]))('draws the page of %s', (key) => drawn(`/datasets/${key}`))

  it.each(getState().projects.map((p) => [p.id + ' ' + p.task, p.datasetKey, p.id]))('draws the workspace of %s', (_label, key, id) => drawn(`/datasets/${key}/annotate/${id}`))
})

describe('pre-annotation', () => {
  it('opens from the annotation tab, starts a run and shows its progress', async () => {
    const { default: userEvent } = await import('@testing-library/user-event')
    const { screen, within } = await import('@testing-library/react')
    const user = userEvent.setup()
    at('/datasets/mitchou/movie-reviews-fr')
    await user.click(await screen.findByRole('tab', { name: /annotation/i }))
    const buttons = await screen.findAllByRole('button', { name: /pré-annotation|pre-annotation/i })
    expect(buttons.length).toBeGreaterThan(0)
    await user.click(buttons[0])
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(/Quel modèle choisir|Which model to choose/i)).toBeTruthy()
    await user.click(within(dialog).getByRole('button', { name: /lancer|start/i }))
    expect((await within(dialog).findAllByText(/en cours|running/i)).length).toBeGreaterThan(0)
  })
})
