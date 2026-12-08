import { ArrowLeft, Check, Sparkles, X } from 'lucide-react'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { Container } from '@/components/Container'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { useApplyColumn, useColumnSuggestions, useColumnSummary, useDeleteColumn, useMyColumns, usePutColumn, useRejectSuggestion, useSchema } from './api/columns'
import { useProgress } from './api/tasks'
import type { ApiColumnDescription, ApiColumnSuggestion, ApiColumnSummary, ApiSchemaColumn, ApiTask } from './api/types'
import { VALUE_TYPES, type ValueType } from './format'
import { StringListInput } from './StringListInput'

/** What I say of one column. Made again when my saved description changes, so it starts from it without an effect. */
function ColumnForm({ task, column, mine, suggestion }: { task: ApiTask; column: ApiSchemaColumn; mine: ApiColumnDescription | undefined; suggestion: ApiColumnSuggestion | undefined }) {
  const { t } = useTranslation()
  const put = usePutColumn(task.id)
  const remove = useDeleteColumn(task.id)
  const reject = useRejectSuggestion(task.id)
  const shown = useRef(Date.now())
  // A proposal of a model is where the form starts, until I describe the column.
  const start = mine ?? suggestion
  const [role, setRole] = useState(start?.roleLabelId ?? '')
  const [valueType, setValueType] = useState<ValueType>(start?.valueType ?? column.valueType)
  const [formats, setFormats] = useState(start?.formats ?? column.formats)
  const [unit, setUnit] = useState(start?.unit ?? column.unit ?? '')
  const [description, setDescription] = useState(start?.description ?? column.description)
  const open = task.canAnnotate && task.status === 'open'
  const busy = put.isPending || remove.isPending || reject.isPending
  const id = `col-${column.name}`
  const proposed = mine ? undefined : suggestion
  const save = () => put.mutate({ column: column.name, roleLabelId: role || null, valueType, formats, unit: unit.trim() || null, description: description.trim(), proposalId: proposed?.id, decisionMs: proposed ? Date.now() - shown.current : undefined })

  return (
    <li className="space-y-3 rounded-xl border p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="font-medium">{column.name}</h2>
        <Badge variant="outline">{column.dtype}</Badge>
        {column.role && <Badge variant="secondary">{column.role}</Badge>}
        {mine && <Badge><Check className="size-3" />{t('datasets.annotation.api.columns.described')}</Badge>}
      </div>
      {proposed && (
        <div role="status" className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm">
          <Sparkles className="size-4 shrink-0 text-amber-600" />
          <div className="min-w-0 flex-1">
            <span className="font-medium">{t('datasets.annotation.api.columns.suggested')}</span>
            {proposed.confidence !== null && <Badge variant="outline" className="ml-2">{t('datasets.annotation.pre.confidence', { n: Math.round(proposed.confidence * 100) })}</Badge>}
            <p className="text-xs text-muted-foreground">{t('datasets.annotation.pre.hint')}</p>
          </div>
          <div className="flex gap-1.5">
            <Button size="sm" variant="outline" disabled={!open || busy} aria-label={t('datasets.annotation.api.columns.rejectOf', { column: column.name })} onClick={() => reject.mutate({ id: proposed.id, decisionMs: Date.now() - shown.current })}><X />{t('datasets.annotation.pre.reject')}</Button>
            <Button size="sm" disabled={!open || busy} aria-label={t('datasets.annotation.api.columns.keepOf', { column: column.name })} onClick={save}><Check />{t('datasets.annotation.pre.accept')}</Button>
          </div>
        </div>
      )}
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="space-y-1.5">
          <label htmlFor={`${id}-role`} className="text-sm font-medium">{t('datasets.annotation.api.columns.role')}</label>
          <select id={`${id}-role`} disabled={!open} value={role} onChange={(e) => setRole(e.target.value)} className="h-9 w-full rounded-md border bg-background px-2 text-sm">
            <option value="">{t('datasets.annotation.api.columns.noRole')}</option>
            {task.labels.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
        </div>
        <div className="space-y-1.5">
          <label htmlFor={`${id}-type`} className="text-sm font-medium">{t('datasets.annotation.valueType')}</label>
          <select id={`${id}-type`} disabled={!open} value={valueType} onChange={(e) => setValueType(e.target.value as ValueType)} className="h-9 w-full rounded-md border bg-background px-2 text-sm">
            {VALUE_TYPES.map((v) => <option key={v} value={v}>{t(`datasets.annotation.types.${v}`)}</option>)}
          </select>
        </div>
        <div className="space-y-1.5">
          <label htmlFor={`${id}-unit`} className="text-sm font-medium">{t('datasets.annotation.scale.unit')}</label>
          <Input id={`${id}-unit`} disabled={!open} value={unit} onChange={(e) => setUnit(e.target.value)} />
        </div>
      </div>
      <div className="space-y-1.5">
        <span className="text-sm font-medium">{t('datasets.annotation.formats')}</span>
        <StringListInput mono value={formats} onChange={setFormats} label={`${t('datasets.annotation.formats')} · ${column.name}`} placeholder={t(valueType === 'date' ? 'datasets.annotation.formatDate' : 'datasets.annotation.formatOther')} />
      </div>
      <div className="space-y-1.5">
        <label htmlFor={`${id}-desc`} className="text-sm font-medium">{t('datasets.annotation.labelDescription')}</label>
        <Textarea id={`${id}-desc`} rows={2} disabled={!open} value={description} onChange={(e) => setDescription(e.target.value)} />
      </div>
      <ErrorNotice error={put.error ?? remove.error ?? reject.error} />
      <div className="flex justify-end gap-2">
        {mine && open && <Button variant="ghost" disabled={busy} onClick={() => remove.mutate(column.name)}>{t('datasets.annotation.api.columns.remove')}</Button>}
        <Button disabled={!open || busy} aria-label={t('datasets.annotation.api.columns.saveOf', { column: column.name })}
          onClick={save}>{t('datasets.annotation.save')}</Button>
      </div>
    </li>
  )
}

/** For the people who can edit the dataset: what each person said of a column, where they differ, and a button to take one. */
function Proposals({ task, dataset, summary }: { task: ApiTask; dataset: string; summary: ApiColumnSummary[] }) {
  const { t } = useTranslation()
  const apply = useApplyColumn(task.id, dataset)
  const role = (id: string | null) => task.labels.find((l) => l.id === id)?.name ?? '—'
  const withProposals = summary.filter((c) => c.proposals.length > 0)
  if (withProposals.length === 0) return <p className="rounded-lg border border-dashed py-6 text-center text-sm text-muted-foreground">{t('datasets.annotation.api.columns.noProposal')}</p>
  return (
    <ul className="space-y-3">
      {withProposals.map(({ column, proposals, disagreements }) => (
        <li key={column.name} className="rounded-xl border p-4">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-medium">{column.name}</h3>
            {disagreements.length > 0 && <Badge variant="outline" className="border-destructive text-destructive">{t('datasets.annotation.api.columns.disagree', { fields: disagreements.map((f) => t(`datasets.annotation.api.columns.field.${f}`)).join(', ') })}</Badge>}
          </div>
          <p className="mt-1 text-xs text-muted-foreground">{t('datasets.annotation.api.columns.reference', { type: t(`datasets.annotation.types.${column.valueType}`), role: column.role ?? '—' })}</p>
          <ul className="mt-2 space-y-1.5">
            {proposals.map((p) => (
              <li key={p.annotator} className="flex flex-wrap items-center gap-2 rounded-md bg-muted/40 px-2.5 py-1.5 text-sm">
                <span className="font-medium">{p.annotatorUsername}</span>
                <span>{role(p.roleLabelId)}</span>
                <span>{t(`datasets.annotation.types.${p.valueType}`)}</span>
                {p.formats.length > 0 && <span className="font-mono text-xs">{p.formats.join(' | ')}</span>}
                {p.unit && <span>{p.unit}</span>}
                {p.description && <span className="text-muted-foreground">{p.description}</span>}
                <Button size="sm" variant="outline" className="ml-auto" disabled={apply.isPending} aria-label={t('datasets.annotation.api.columns.applyOf', { user: p.annotatorUsername, column: column.name })}
                  onClick={() => apply.mutate({ column: column.name, annotator: p.annotator })}>{t('datasets.annotation.api.columns.apply')}</Button>
              </li>
            ))}
          </ul>
        </li>
      ))}
      <ErrorNotice error={apply.error} />
    </ul>
  )
}

/** Where one describes the columns of a table (role, type, formats, unit, meaning), and where the editors take a proposal. */
export function ColumnsWorkspace({ owner, name, task }: { owner: string; name: string; task: ApiTask }) {
  const { t } = useTranslation()
  const dataset = `${owner}/${name}`
  const schema = useSchema(dataset)
  const mine = useMyColumns(task.id)
  const progress = useProgress(task.id)
  const summary = useColumnSummary(task.id, task.canEdit)
  const suggestions = useColumnSuggestions(task.id, task.canAnnotate)
  const suggested = new Map((suggestions.data ?? []).map((s) => [s.column, s]))
  const described = new Map((mine.data ?? []).map((c) => [c.column, c]))

  return (
    <Container className="max-w-4xl py-6">
      <Link to={`/datasets/${owner}/${name}`} className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" />{dataset}</Link>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-semibold">{task.name}</h1>
        <Badge variant="secondary">{t('datasets.annotation.tasks.column_schema.title')}</Badge>
        {task.status === 'closed' && <Badge variant="outline">{t('datasets.annotation.api.status.closed')}</Badge>}
        <span className="ml-auto text-sm text-muted-foreground">{t('datasets.annotation.api.columns.progress', { done: progress.data?.mine ?? 0, total: progress.data?.total ?? 0 })}</span>
      </div>
      {task.status === 'closed' && <p className="mt-2 text-sm text-muted-foreground">{t('datasets.annotation.api.statusHint.closed')}</p>}
      <p className="mt-2 text-sm text-muted-foreground">{t('datasets.annotation.api.columns.hint')}</p>

      {schema.isError && <ErrorNotice error={schema.error} className="mt-4 text-sm text-destructive" />}
      {(schema.isPending || mine.isPending) && <Skeleton className="mt-4 h-64 rounded-xl" />}
      {schema.data && mine.data && (
        <ul className="mt-4 space-y-3" aria-label={t('datasets.annotation.api.columns.list')}>
          {schema.data.columns.map((c) => <ColumnForm key={`${c.name}:${described.get(c.name)?.updatedAt ?? ''}:${c.role ?? ''}:${c.valueType}:${suggested.get(c.name)?.id ?? ''}`} task={task} column={c} mine={described.get(c.name)} suggestion={suggested.get(c.name)} />)}
        </ul>
      )}

      {task.canEdit && (
        <section className="mt-8 space-y-3">
          <h2 className="text-lg font-semibold">{t('datasets.annotation.api.columns.proposals')}</h2>
          <p className="text-sm text-muted-foreground">{t('datasets.annotation.api.columns.proposalsHint')}</p>
          {summary.isError && <ErrorNotice error={summary.error} />}
          {summary.data && <Proposals task={task} dataset={dataset} summary={summary.data} />}
        </section>
      )}
    </Container>
  )
}
