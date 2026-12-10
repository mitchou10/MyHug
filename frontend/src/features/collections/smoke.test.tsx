import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it } from 'vitest'
import { AuthProvider } from '@/auth/AuthProvider'
import { bob, stubBackend, testQueryClient } from '@/test/render'
import type { SeedCollection } from '@/test/fakeCollectionsApi'
import type { SeedDataset } from '@/test/fakeDatasetsApi'
import type { SeedModel } from '@/test/fakeModelsApi'
import { DatasetDetailPage } from '../datasets/pages/DatasetDetailPage'
import { ModelDetailPage } from '../models/pages/ModelDetailPage'
import { CollectionDetailPage } from './pages/CollectionDetailPage'
import { CollectionsPage } from './pages/CollectionsPage'

// What the API holds: the datasets, the models and the collections that mention them.
const DATASETS: SeedDataset[] = [{ owner: 'mitchou', name: 'street-signs', description: 'Road signs.', modality: 'image' }]

const MODELS: SeedModel[] = [
  { owner: 'mitchou', name: 'sentiment-fr-v2', description: 'Sentiment of French texts.' },
  { owner: 'lab', name: 'zero-shot-text' },
  { owner: 'lab', name: 'diarizer-v1' },
  { owner: 'lab', name: 'ner-legal-v1', description: 'Legal entities.' },
]

const COLLECTIONS: SeedCollection[] = [
  {
    owner: 'bob', title: 'Analyse de sentiment en français', slug: 'sentiment-francais', likes: 24, updatedAt: '2026-11-20T09:00:00Z',
    description: 'Les modèles qui en tirent un sentiment.',
    items: [
      { type: 'model', ref: 'mitchou/sentiment-fr-v2', note: 'Le plus précis, un peu lent.' },
      { type: 'model', ref: 'lab/zero-shot-text', note: 'Pour démarrer sans données.' },
    ],
  },
  {
    owner: 'lab', title: 'Vision routière', slug: 'vision-routiere', likes: 41, updatedAt: '2026-11-18T09:00:00Z',
    items: [
      { type: 'dataset', ref: 'mitchou/street-signs' },
      { type: 'model', ref: 'lab/detector-v3', note: 'Détection des panneaux.' },
    ],
  },
  { owner: 'bob', title: 'Parole en centre d’appel', visibility: 'private', updatedAt: '2026-11-22T09:00:00Z', items: [{ type: 'model', ref: 'lab/diarizer-v1' }] },
  { owner: 'ada', title: 'Les notes d’Ada', visibility: 'private' },
]

function at(path: string) {
  const backend = stubBackend(bob, undefined, { models: MODELS, datasets: DATASETS, collections: COLLECTIONS })
  const view = render(
    <QueryClientProvider client={testQueryClient()}>
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/collections" element={<CollectionsPage />} />
            <Route path="/collections/:owner/:slug" element={<CollectionDetailPage />} />
            <Route path="/datasets/:owner/:name" element={<DatasetDetailPage />} />
            <Route path="/models/:owner/:name" element={<ModelDetailPage />} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  )
  return { ...view, backend }
}

describe('collections', () => {
  it('lists the public collections and your private ones, and filters yours', async () => {
    const user = userEvent.setup()
    const { container } = at('/collections')
    expect(await screen.findByText('Vision routière')).toBeTruthy()
    expect(container.textContent).toContain('Parole en centre d’appel') // private, but it is yours
    expect(container.textContent).not.toContain('Les notes d’Ada') // private, and not yours
    await user.click(screen.getByRole('button', { name: /^(Les miennes|Mine)$/ }))
    await waitFor(() => expect(container.textContent).not.toContain('Vision routière')) // owned by lab
    expect(container.textContent).toContain('Parole en centre d’appel')
  })

  it('sorts by likes or by the latest change, and searches', async () => {
    const user = userEvent.setup()
    const { container } = at('/collections')
    await screen.findByText('Vision routière')
    const titles = () => [...container.querySelectorAll('a h3, a [data-slot="card-title"]')].map((n) => n.textContent)
    expect(titles()[0]).toBe('Vision routière') // the most liked
    await user.click(screen.getByRole('button', { name: /^(Récentes|Recent)$/ }))
    await waitFor(() => expect(titles()[0]).toBe('Parole en centre d’appel'))
    await user.type(screen.getByPlaceholderText(/rechercher|search/i), 'vision')
    await waitFor(() => expect(container.textContent).not.toContain('Parole en centre'))
  })

  it('shows the items of a collection with their notes, a model or dataset that is not there as missing', async () => {
    const { container } = at('/collections/lab/vision-routiere')
    expect(await screen.findByText('mitchou/street-signs')).toBeTruthy() // a dataset of the API, drawn as a card
    expect(container.textContent).toContain('Détection des panneaux.')
    expect(await screen.findAllByText(/lab\/detector-v3 · /)).toBeTruthy() // not in the API: shown as missing
  })

  it('does not show a private collection of somebody else', async () => {
    at('/collections/ada/les-notes-d-ada')
    expect(await screen.findByRole('heading', { name: /page not found|page introuvable/i })).toBeTruthy()
  })

  it('lets the owner add an item, write a note, move it and take it out', async () => {
    const user = userEvent.setup()
    const { container, backend } = at('/collections/bob/sentiment-francais')
    expect(await screen.findByText('mitchou/sentiment-fr-v2')).toBeTruthy()
    await user.click(screen.getByRole('button', { name: /ajouter des éléments|add items/i }))
    const dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: /^(Modèles|Models)$/ }))
    await user.type(within(dialog).getByLabelText(/rechercher|search/i), 'ner-legal')
    await user.click(await within(dialog).findByRole('button', { name: /^(Ajouter|Add)$/ }))
    await user.keyboard('{Escape}')
    await waitFor(() => expect(container.textContent).toContain('lab/ner-legal-v1'))

    const stored = () => backend.collections.collections.find((c) => c.slug === 'sentiment-francais')!
    expect(stored().items.map((i) => i.ref)).toEqual(['mitchou/sentiment-fr-v2', 'lab/zero-shot-text', 'lab/ner-legal-v1'])

    const note = screen.getAllByLabelText(/pourquoi|why is it here/i)[2]
    await user.type(note, 'Pour le droit.')
    await user.tab()
    await waitFor(() => expect(stored().items[2].note).toBe('Pour le droit.'))

    await user.click(screen.getAllByRole('button', { name: /monter|move up/i })[2])
    await waitFor(() => expect(stored().items.map((i) => i.ref)).toEqual(['mitchou/sentiment-fr-v2', 'lab/ner-legal-v1', 'lab/zero-shot-text']))

    await user.click(screen.getAllByRole('button', { name: /retirer de la collection|remove from the collection/i })[0])
    await waitFor(() => expect(container.textContent).not.toContain('mitchou/sentiment-fr-v2'))
    expect(stored().items).toHaveLength(2)
  })

  it('likes and unlikes a collection, the count coming from the server', async () => {
    const user = userEvent.setup()
    at('/collections/lab/vision-routiere')
    const heart = await screen.findByRole('button', { pressed: false, name: '41' })
    await user.click(heart)
    expect((await screen.findByRole('button', { pressed: true, name: '42' }))).toBeTruthy()
    await user.click(screen.getByRole('button', { pressed: true, name: '42' }))
    expect((await screen.findByRole('button', { pressed: false, name: '41' }))).toBeTruthy()
  })

  it('edits and deletes a collection of mine', async () => {
    const user = userEvent.setup()
    const { backend } = at('/collections/bob/sentiment-francais')
    await user.click(await screen.findByRole('button', { name: /^(Modifier|Edit)$/ }))
    const dialog = await screen.findByRole('dialog')
    const title = within(dialog).getByLabelText(/^(Titre|Title)$/)
    await user.clear(title)
    await user.type(title, 'Sentiment')
    await user.click(within(dialog).getByRole('button', { name: /enregistrer|save/i }))
    expect(await screen.findByRole('heading', { name: 'Sentiment' })).toBeTruthy()
    await user.click(screen.getByRole('button', { name: /supprimer|delete/i }))
    await user.click(await screen.findByRole('button', { name: /confirmer|confirm|supprimer|delete/i }))
    await waitFor(() => expect(backend.collections.collections.some((c) => c.slug === 'sentiment-francais')).toBe(false))
  })

  it('adds a dataset to a collection from its page, and makes a new one on the spot', async () => {
    const user = userEvent.setup()
    const { backend } = at('/datasets/mitchou/street-signs')
    await user.click(await screen.findByRole('button', { name: /ajouter à une collection|add to a collection/i }))
    const dialog = await screen.findByRole('dialog')
    await user.click(await within(dialog).findByRole('checkbox', { name: /sentiment/i })) // one of mine
    await waitFor(() => expect(backend.collections.collections.find((c) => c.slug === 'sentiment-francais')!.items.map((i) => i.ref)).toContain('mitchou/street-signs'))
    await user.type(within(dialog).getByLabelText(/^(Titre|Title)$/), 'Séries de ventes')
    await user.click(within(dialog).getByRole('button', { name: /créer|create/i }))
    expect(await within(dialog).findByText('Séries de ventes')).toBeTruthy()
    expect(backend.collections.collections.find((c) => c.title === 'Séries de ventes')!.items.map((i) => i.ref)).toEqual(['mitchou/street-signs'])
  })

  it('shows on the page of a model the collections it is in, yours included', async () => {
    const { container } = at('/models/lab/diarizer-v1')
    await screen.findByRole('heading', { name: 'lab/diarizer-v1' })
    await waitFor(() => expect(container.textContent).toContain('Parole en centre d’appel')) // it is yours, so you see it
  })
})
