import { screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { renderWithProviders } from '@/test/render'
import type { Dataset } from '../../mockData'
import { AudioViewer } from './AudioViewer'
import { VideoViewer } from './VideoViewer'

const dataset = (modality: string) => ({ owner: 'ada', name: 'clips', modality, fromApi: true, sample: [] }) as unknown as Dataset
const file = (path: string, content_type: string, extra = {}) => ({ path, size_bytes: 10, sha256: null, content_type, split: null, rows: null, columnar: false, ...extra })

function stub(files: unknown[]) {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => (url === '/api/datasets/ada/clips/files' ? { ok: true, status: 200, json: async () => files } : { ok: false, status: 404, json: async () => ({}) })))
}

it('plays the real sounds of a dataset of the API, from the stream of the storage', async () => {
  stub([file('b.wav', 'audio/wav', { duration_s: 2.5 }), file('a.wav', 'audio/wav'), file('notes.txt', 'text/plain')])
  const { container } = renderWithProviders(<AudioViewer dataset={dataset('audio')} />)
  await screen.findByText('a.wav')
  expect([...container.querySelectorAll('audio')].map((a) => a.getAttribute('src'))).toEqual(['/api/datasets/ada/clips/files/a.wav?format=stream', '/api/datasets/ada/clips/files/b.wav?format=stream'])
})

it('plays the real videos, the light copy when the system made one', async () => {
  stub([file('x.mp4', 'video/mp4', { prepared: true, duration_s: 75 }), file('y.mp4', 'video/mp4')])
  const { container } = renderWithProviders(<VideoViewer dataset={dataset('video')} />)
  expect(await screen.findByText('1:15')).toBeTruthy()
  expect([...container.querySelectorAll('video')].map((v) => v.getAttribute('src'))).toEqual(['/api/datasets/ada/clips/files/x.mp4?format=proxy', '/api/datasets/ada/clips/files/y.mp4?format=stream'])
})

it('says so when there is no sound or no video', async () => {
  stub([file('a.csv', 'text/csv')])
  renderWithProviders(<AudioViewer dataset={dataset('audio')} />)
  expect(await screen.findByText(/no sound in this dataset|aucun son/i)).toBeTruthy()
})
