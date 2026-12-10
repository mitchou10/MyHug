import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { SeedDataset, SeedTask } from '@/test/fakeDatasetsApi'
import { bob, renderApp, stubBackend } from '@/test/render'

const FILM: SeedDataset = {
  owner: 'bob', name: 'subtitles', description: 'Lines of a film.', columns: ['text', 'french'],
  splits: { train: [['Good morning', 'Bonjour'], ['See you soon', 'À bientôt']] },
}
const TRANSLATE: SeedTask = { dataset: 'bob/subtitles', name: 'Translate', type: 'text_to_text', instruction: 'Translate into French', referenceColumn: 'french', maxAnswers: 2, createdBy: 'bob' }
const PLAIN: SeedTask = { dataset: 'bob/subtitles', name: 'Rewrite', type: 'text_to_text', createdBy: 'bob' }

async function open(path: string, tasks: SeedTask[] = [TRANSLATE, PLAIN]) {
  const backend = stubBackend(bob, undefined, { datasets: [FILM], tasks })
  const router = renderApp(path)
  await screen.findByRole('button', { name: 'Open the user menu' })
  const task = (name: string) => backend.datasets.tasks.find((t) => t.wire.name === name)!
  return { ...backend, router, task, go: (name: string) => router.navigate(`/datasets/bob/subtitles/annotate/${task(name).wire.id}`) }
}

it('makes a task with an instruction, a reference column and several texts per row', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/subtitles', [])
  await user.click(await screen.findByRole('tab', { name: 'Annotation' }))
  await user.click(await screen.findByRole('button', { name: /New/ }))
  const dialog = await screen.findByRole('dialog')
  await user.click(within(dialog).getByRole('button', { name: /Text to text/ }))
  await user.type(within(dialog).getByLabelText('Name'), 'Translate')
  expect(within(dialog).queryByRole('button', { name: 'Add a label' })).not.toBeInTheDocument()
  await user.selectOptions(within(dialog).getByLabelText('Column of the text'), 'text')
  await user.selectOptions(within(dialog).getByLabelText('Column of references (optional)'), 'french')
  await user.type(within(dialog).getByLabelText('Instruction'), 'Translate into French')
  await user.clear(within(dialog).getByLabelText('Texts per row (1 to 5)'))
  await user.type(within(dialog).getByLabelText('Texts per row (1 to 5)'), '2')
  await user.click(within(dialog).getByRole('button', { name: 'Create' }))
  await waitFor(() => expect(b.datasets.tasks).toHaveLength(1))
  expect(b.datasets.tasks[0].wire).toMatchObject({ type: 'text_to_text', config: { text_column: 'text', reference_column: 'french', instruction: 'Translate into French', max_answers: 2 } })
  expect(b.datasets.tasks[0].wire.labels).toEqual([])
})

it('shows the instruction, the source and the reference, and sends the text written', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/subtitles')
  b.go('Translate')
  expect(await screen.findByText('Translate into French')).toBeInTheDocument()
  expect(screen.getByText('Good morning')).toBeInTheDocument()
  expect(screen.getByText('Bonjour')).toBeInTheDocument() // the reference, to compare with
  expect(screen.getByRole('button', { name: /Submit/ })).toBeDisabled()
  await user.type(screen.getByLabelText('Text 1'), '  Bonjour à tous ')
  await user.click(screen.getByRole('button', { name: 'Add another text' }))
  await user.type(screen.getByLabelText('Text 2'), 'Salut')
  expect(screen.getByRole('button', { name: 'Add another text' })).toBeDisabled() // the task takes 2
  await user.click(screen.getByRole('button', { name: /Submit/ }))
  expect(await screen.findByText('See you soon')).toBeInTheDocument() // on to the next row
  expect([...b.task('Translate').answers.values()][0]).toMatchObject({ row_index: 0, captions: ['Bonjour à tous', 'Salut'] })
})

it('copies the source to rewrite it, and submits with Ctrl + Enter', async () => {
  const user = userEvent.setup()
  const b = await open('/datasets/bob/subtitles')
  b.go('Rewrite')
  await screen.findByText('Good morning')
  expect(screen.queryByText('Reference')).not.toBeInTheDocument() // this task has no reference
  expect(screen.queryByRole('button', { name: 'Add another text' })).not.toBeInTheDocument() // one text per row
  await user.click(screen.getByRole('button', { name: 'Copy the source' }))
  expect(screen.getByLabelText('Your text')).toHaveValue('Good morning')
  await user.type(screen.getByLabelText('Your text'), '!{Control>}{Enter}{/Control}')
  await waitFor(() => expect(b.task('Rewrite').answers.size).toBe(1))
  expect([...b.task('Rewrite').answers.values()][0].captions).toEqual(['Good morning!'])
})
