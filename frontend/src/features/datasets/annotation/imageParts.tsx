import { Check, SkipForward, Trash2 } from 'lucide-react'
import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Button } from '@/components/ui/button'
import { useDeleteAnswer, usePutAnswer, type AnswerInput } from './api/tasks'
import type { RowFormProps } from './TaskShell'

/** The image of a row. Its size, when the server knows it, is given to the browser so that the page does not jump. */
export function Picture({ row }: Pick<RowFormProps, 'row'>) {
  const { t } = useTranslation()
  const image = row.image
  if (!image) return null
  return (
    <div className="mt-6 flex justify-center rounded-xl border bg-muted/30 p-3">
      <img src={image.url} alt={t('datasets.annotation.image.alt', { path: image.path })} width={image.width ?? undefined} height={image.height ?? undefined} className="max-h-[60vh] w-auto max-w-full object-contain" />
    </div>
  )
}

/** What every form of an image has in common: saving, taking back, the keys and the buttons. */
export function useAnswer({ task, split, row, last, onNext }: RowFormProps, ready: boolean, body: () => Omit<AnswerInput, 'split' | 'rowIndex'>) {
  const put = usePutAnswer(task.id)
  const remove = useDeleteAnswer(task.id)
  const open = task.canAnnotate && task.status === 'open'
  const busy = put.isPending || remove.isPending
  const submit = () => {
    if (!open || !ready || busy) return
    put.mutate({ split, rowIndex: row.rowIndex, ...body() }, { onSuccess: () => { if (!last) onNext() } })
  }
  return { put, remove, open, busy, submit, error: put.error ?? remove.error }
}

export function Footer({ props, answer, ready, onTakeBack }: { props: RowFormProps; answer: ReturnType<typeof useAnswer>; ready: boolean; onTakeBack: () => void }) {
  const { t } = useTranslation()
  const { row, split, last, onNext } = props
  return (
    <>
      <ErrorNotice error={answer.error} className="mt-3 text-sm text-destructive" />
      <div className="mt-6 flex items-center justify-between gap-2">
        <div className="flex gap-1">
          <Button variant="ghost" disabled={last} onClick={onNext}><SkipForward />{t('datasets.annotation.skip')}</Button>
          {row.mine && answer.open && <Button variant="ghost" disabled={answer.busy} onClick={() => answer.remove.mutate({ split, rowIndex: row.rowIndex }, { onSuccess: onTakeBack })}><Trash2 />{t('datasets.annotation.api.remove')}</Button>}
        </div>
        <Button disabled={!answer.open || !ready || answer.busy} onClick={answer.submit}><Check />{t('datasets.annotation.submit')} <kbd className="rounded bg-primary-foreground/20 px-1.5 text-xs">↵</kbd></Button>
      </div>
    </>
  )
}

/** Keys 1, 2, 3… choose a label, Enter sends: not while typing in a field. */
export function useKeys(on: (key: string) => void) {
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest('textarea,input')) return
      on(e.key)
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  })
}
