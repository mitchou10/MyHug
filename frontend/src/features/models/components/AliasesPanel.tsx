import { X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useAliases, useDeleteAlias, useSetAlias } from '../api/aliases'
import type { Model } from '../types'

/** The aliases of a model and where each one points, with the people who may edit it moving them, and the history of the moves. */
export function AliasesPanel({ model, versions }: { model: Model; versions: number[] }) {
  const { t, i18n } = useTranslation()
  const found = useAliases(model)
  const set = useSetAlias(model)
  const remove = useDeleteAlias(model)
  const [name, setName] = useState('')
  const [version, setVersion] = useState<number>(versions[0] ?? 0)
  if (!found.data) return null
  const { aliases, moves } = found.data
  return (
    <section className="space-y-2" data-testid="aliases">
      <h2 className="text-sm font-medium">{t('models.aliases.title')}</h2>
      <ErrorNotice error={set.error ?? remove.error} />
      <ul className="flex flex-wrap gap-1.5">
        {aliases.map((a) => (
          <li key={a.name} className="flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs">
            <span className="font-medium">{a.name}</span>
            <span className="text-muted-foreground">→ v{a.version}</span>
            {a.automatic && <Badge variant="outline">{t('models.aliases.automatic')}</Badge>}
            {model.canEdit && !a.automatic && (
              <button type="button" aria-label={t('models.aliases.remove', { name: a.name })} onClick={() => remove.mutate(a.name)}><X className="size-3" /></button>
            )}
          </li>
        ))}
      </ul>
      {model.canEdit && versions.length > 0 && (
        <form
          className="flex items-center gap-2"
          onSubmit={(e) => { e.preventDefault(); if (name) set.mutate({ alias: name, version }, { onSuccess: () => setName('') }) }}
        >
          <Input className="h-8 w-40" value={name} onChange={(e) => setName(e.target.value.toLowerCase())} placeholder={t('models.aliases.name')} aria-label={t('models.aliases.name')} />
          <select className="h-8 rounded-md border bg-background px-2 text-sm" value={version} onChange={(e) => setVersion(Number(e.target.value))} aria-label={t('models.aliases.version')}>
            {versions.map((v) => <option key={v} value={v}>v{v}</option>)}
          </select>
          <Button type="submit" size="sm" disabled={!name || set.isPending}>{t('models.aliases.point')}</Button>
        </form>
      )}
      {moves.length > 0 && (
        <details className="text-xs">
          <summary className="cursor-pointer text-muted-foreground">{t('models.aliases.history')}</summary>
          <ul className="mt-1.5 space-y-0.5">
            {moves.map((m, i) => (
              <li key={i}>
                <span className="font-medium">{m.alias}</span>{' '}
                {m.action === 'removed' ? t('models.aliases.removed', { from: m.from }) : t('models.aliases.moved', { from: m.from ?? '—', to: m.to })}
                <span className="text-muted-foreground"> · {m.by} · {new Date(m.at).toLocaleDateString(i18n.language)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  )
}
