import { screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { renderWithProviders } from '@/test/render'
import type { Dataset } from '../../mockData'
import { ImageViewer } from './ImageViewer'

const dataset = { owner: 'ada', name: 'coco', modality: 'image', fromApi: true, sample: [] } as unknown as Dataset
const file = (path: string, content_type = 'image/jpeg') => ({ path, size_bytes: 10, sha256: null, content_type, split: null, rows: null, columnar: false })

function show(files: unknown[]) {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => (url === '/api/datasets/ada/coco/files' ? { ok: true, status: 200, json: async () => files } : { ok: false, status: 404, json: async () => ({}) })))
  return renderWithProviders(<ImageViewer dataset={dataset} />)
}

it('shows the real images of a dataset of the API, from the storage, and not the other files', async () => {
  show([file('train/b.jpg'), file('train/a.jpg'), file('annotations.json', 'application/json')])
  const images = await screen.findAllByRole('img')
  expect(images.map((i) => i.getAttribute('src'))).toEqual(['/api/datasets/ada/coco/files/train/a.jpg', '/api/datasets/ada/coco/files/train/b.jpg'])
})

it('says so when the dataset holds no image', async () => {
  show([file('annotations.json', 'application/json')])
  expect(await screen.findByText(/no image in this dataset|aucune image/i)).toBeTruthy()
})
