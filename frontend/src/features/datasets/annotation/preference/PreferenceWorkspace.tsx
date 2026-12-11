import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import { Footer, useAnswer, useKeys } from '../imageParts'
import { TaskShell, type RowFormProps } from '../TaskShell'
import type { ApiTask } from '../api/types'

/** The two outputs side by side, in the order this annotator is shown (so that the place does not decide), and what is chosen. */
function PreferenceForm(props: RowFormProps) {
  const { t } = useTranslation()
  const { task, row } = props
  const start = row.mine ?? row.proposal?.answer
  const [choice, setChoice] = useState<string | null>(start?.labelId ?? null)
  const [criteria, setCriteria] = useState<string[]>(start?.criteria ?? [])
  const [reason, setReason] = useState(start?.reason ?? '')
  const idOf = (name: string) => task.labels.find((l) => l.name === name)?.id ?? null
  const first = row.shownFirst ?? 'A'
  const order: ('A' | 'B')[] = first === 'A' ? ['A', 'B'] : ['B', 'A']
  const outputs = row.outputs ?? []
  const sides = order.map((name, place) => ({ name, id: idOf(name), text: outputs[name === 'A' ? 0 : 1] ?? '', key: String(place + 1) }))
  const tie = idOf('tie')
  const answer = useAnswer(props, choice !== null, () => ({ labelId: choice, criteria: criteria.length ? criteria : [], reason: reason.trim() || null }))
  useKeys((key) => {
    if (!answer.open) return
    if (key === '1' || key === '2') setChoice(sides[Number(key) - 1].id)
    else if (key === '3') setChoice(tie)
    else if (key === 'Enter') answer.submit()
  })
  const toggle = (c: string) => setCriteria((all) => (all.includes(c) ? all.filter((x) => x !== c) : [...all, c]))
  return (
    <>
      {task.instruction && <p className="mt-6 rounded-lg border border-primary/30 bg-primary/5 p-3 text-sm" role="note"><span className="font-medium">{t('datasets.annotation.preference.instruction')} </span>{task.instruction}</p>}
      {row.text && (
        <div className="mt-4 rounded-xl border p-6">
          <div className="mb-3 flex items-center gap-2 text-xs text-muted-foreground">
            <span>{t('datasets.annotation.preference.prompt')}</span>
            {row.mine && <Badge variant="outline">{t('datasets.annotation.api.answered')}</Badge>}
          </div>
          <p className="text-lg leading-relaxed whitespace-pre-wrap">{row.text}</p>
        </div>
      )}
      <p className="mt-4 text-sm font-medium">{t('datasets.annotation.preference.question')}</p>
      <div className="mt-2 grid gap-3 md:grid-cols-2">
        {sides.map((s, place) => (
          <button key={s.name} type="button" disabled={!answer.open} aria-pressed={choice === s.id} aria-label={t('datasets.annotation.preference.outputLabel', { n: place + 1 })} onClick={() => setChoice(s.id)}
            className={cn('rounded-xl border p-4 text-left transition-colors hover:bg-muted/40 disabled:opacity-60', choice === s.id && 'border-primary bg-primary/5 ring-1 ring-primary')}>
            <div className="mb-2 flex items-center justify-between text-xs text-muted-foreground">
              <span>{t('datasets.annotation.preference.outputLabel', { n: place + 1 })}</span>
              <kbd className="rounded bg-muted px-1.5">{s.key}</kbd>
            </div>
            <p className="whitespace-pre-wrap text-sm leading-relaxed">{s.text}</p>
            <p className="mt-3 text-xs font-medium text-primary">{t(place === 0 ? 'datasets.annotation.preference.left' : 'datasets.annotation.preference.right')}</p>
          </button>
        ))}
      </div>
      <div className="mt-3 flex justify-center">
        <Button variant={choice === tie ? 'default' : 'outline'} aria-pressed={choice === tie} disabled={!answer.open} onClick={() => setChoice(tie)}>{t('datasets.annotation.preference.tie')} <kbd className="ml-1 rounded bg-muted px-1.5 text-xs text-foreground">3</kbd></Button>
      </div>
      {task.criteria.length > 0 && (
        <fieldset className="mt-4">
          <legend className="mb-1.5 text-sm font-medium">{t('datasets.annotation.preference.why')}</legend>
          <div className="flex flex-wrap gap-3">
            {task.criteria.map((c) => <label key={c} className="flex items-center gap-1.5 text-sm"><input type="checkbox" disabled={!answer.open} checked={criteria.includes(c)} onChange={() => toggle(c)} />{c}</label>)}
          </div>
        </fieldset>
      )}
      <Textarea className="mt-4" rows={2} aria-label={t('datasets.annotation.reason')} placeholder={t('datasets.annotation.reasonPlaceholder')} disabled={!answer.open} value={reason} onChange={(e) => setReason(e.target.value)} />
      <p className="mt-2 text-xs text-muted-foreground">{t('datasets.annotation.preference.hint')}</p>
      <Footer props={props} answer={answer} ready={choice !== null} onTakeBack={() => { setChoice(null); setCriteria([]); setReason('') }} />
    </>
  )
}

/** Where one says which of two outputs of a prompt is better. */
export function PreferenceWorkspace({ owner, name, task }: { owner: string; name: string; task: ApiTask }) {
  return <TaskShell owner={owner} name={name} task={task} form={(props) => <PreferenceForm {...props} />} />
}
