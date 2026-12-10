import { Copy, Plus, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Footer, useAnswer } from '../imageParts'
import { TaskShell, type RowFormProps } from '../TaskShell'
import type { ApiTask } from '../api/types'

/** The form of one row: what is asked, the source (and the reference to compare with), and the texts to write. */
function WriteForm(props: RowFormProps) {
  const { t } = useTranslation()
  const { task, row } = props
  // A proposal of a model is where the form starts, until I answer: what is to correct.
  const start = row.mine ?? row.proposal?.answer
  const [texts, setTexts] = useState<string[]>(start?.captions.length ? start.captions : [''])
  const kept = texts.map((x) => x.trim()).filter(Boolean)
  const answer = useAnswer(props, kept.length > 0, () => ({ captions: kept }))
  const patch = (i: number, text: string) => setTexts((all) => all.map((x, n) => (n === i ? text : x)))
  const several = task.maxAnswers > 1
  return (
    <>
      {task.instruction && <p className="mt-6 rounded-lg border border-primary/30 bg-primary/5 p-3 text-sm" role="note"><span className="font-medium">{t('datasets.annotation.write.instruction')} </span>{task.instruction}</p>}
      <div className="mt-4 rounded-xl border p-6">
        <div className="mb-3 flex items-center gap-2 text-xs text-muted-foreground">
          <span>{t('datasets.annotation.write.source')} · {task.textColumn}</span>
          {row.mine && <Badge variant="outline">{t('datasets.annotation.api.answered')}</Badge>}
        </div>
        <p className="text-lg leading-relaxed whitespace-pre-wrap">{row.text}</p>
      </div>
      {row.reference !== null && (
        <div className="mt-3 rounded-xl border border-dashed bg-muted/30 p-4">
          <div className="mb-2 text-xs text-muted-foreground">{t('datasets.annotation.write.reference')} · {task.referenceColumn}</div>
          <p className="whitespace-pre-wrap text-sm">{row.reference}</p>
        </div>
      )}
      <div className="mt-4 space-y-2">
        {texts.map((x, i) => (
          <div key={i} className="flex items-start gap-2">
            <Textarea rows={4} autoFocus={i === 0} aria-label={several ? t('datasets.annotation.write.answerN', { n: i + 1 }) : t('datasets.annotation.write.answer')} placeholder={t('datasets.annotation.write.placeholder')} disabled={!answer.open} value={x}
              onChange={(e) => patch(i, e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) answer.submit() }} />
            {texts.length > 1 && <Button size="icon" variant="ghost" disabled={!answer.open} aria-label={`${t('datasets.annotation.write.remove')} ${i + 1}`} onClick={() => setTexts((all) => all.filter((_, n) => n !== i))}><X /></Button>}
          </div>
        ))}
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" disabled={!answer.open || !!texts[0]} onClick={() => patch(0, row.text)}><Copy />{t('datasets.annotation.write.copy')}</Button>
          {several && <Button variant="outline" size="sm" disabled={!answer.open || texts.length >= task.maxAnswers} onClick={() => setTexts((all) => [...all, ''])}><Plus />{t('datasets.annotation.write.add')}</Button>}
          {several && <span className="text-xs text-muted-foreground">{t('datasets.annotation.write.count', { n: texts.length, max: task.maxAnswers })}</span>}
          <span className="ml-auto text-xs text-muted-foreground">{t('datasets.annotation.write.hint')}</span>
        </div>
      </div>
      <Footer props={props} answer={answer} ready={kept.length > 0} onTakeBack={() => setTexts([''])} />
    </>
  )
}

/** Where one writes the text each row should give: a translation, a summary, a rewrite. */
export function TextToTextWorkspace({ owner, name, task }: { owner: string; name: string; task: ApiTask }) {
  return <TaskShell owner={owner} name={name} task={task} form={(props) => <WriteForm {...props} />} />
}
