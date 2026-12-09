import { screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { SeedModel } from '@/test/fakeModelsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

const model = (changes: Partial<SeedModel>): SeedModel => ({ owner: 'ada', name: 'mood', description: 'Mood.', ...changes })

it('says a model is online and which versions a program serves', async () => {
  stubBackend(bob, undefined, { models: [model({ online: true, served_versions: [1, 2] })] })
  renderApp('/models/ada/mood')
  const badge = await screen.findByTestId('presence')
  expect(badge).toHaveTextContent('Online')
  expect(badge).toHaveAttribute('title', 'A program serves v1, v2')
})

it('says a model is offline when nothing serves it', async () => {
  stubBackend(bob, undefined, { models: [model({})] })
  renderApp('/models/ada/mood')
  expect(await screen.findByTestId('presence')).toHaveTextContent('Offline')
})
