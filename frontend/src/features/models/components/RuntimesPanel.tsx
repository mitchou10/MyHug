import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { useAllowExternalRuntimes, useRuntimes } from '../api/runtimes'
import type { Model, ModelRuntime } from '../types'

const versionsOf = (r: ModelRuntime) => (r.serves.length ? r.serves.map((n) => `v${n}`).join(', ') : '—')

const hardwareOf = (r: ModelRuntime) => {
  const h = r.hardware
  if (!h) return null
  const parts = [h.kind.toUpperCase()]
  if (h.gpus) parts.push(`${h.gpus} GPU${h.gpuMemoryGb ? ` · ${h.gpuMemoryGb} GB` : ''}`)
  else if (h.memoryGb) parts.push(`${h.memoryGb} GB RAM`)
  return parts.join(' · ')
}

/** The programs that serve a model: which versions each serves, what it said it runs on and since when it is there. All of it is what the program declared. */
export function RuntimesPanel({ model }: { model: Model }) {
  const { t, i18n } = useTranslation()
  const runtimes = useRuntimes(model)
  const allow = useAllowExternalRuntimes(model)
  if (!model.hasRuntimes && !model.canEdit) return null
  return (
    <section className="space-y-2" data-testid="runtimes">
      <h2 className="text-sm font-medium">{t('models.runtimes.title')}</h2>
      {model.hasRuntimes && runtimes.isError && <ErrorNotice error={runtimes.error} />}
      {model.hasRuntimes && runtimes.data && (
        <ul className="divide-y rounded-lg border">
          {runtimes.data.map((r) => (
            <li key={r.name} className="space-y-0.5 px-3 py-2 text-sm" data-testid={`runtime-${r.name}`}>
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono font-medium">{r.name}</span>
                <span className="text-xs text-muted-foreground">{r.owner}</span>
                <Badge variant={r.online ? 'default' : 'outline'}>{r.online ? t('models.presence.online') : r.left ? t('models.runtimes.left') : t('models.presence.offline')}</Badge>
                <span className="text-xs">{t('models.runtimes.serves', { versions: versionsOf(r) })}</span>
              </div>
              <p className="text-xs text-muted-foreground">
                {[hardwareOf(r), r.codeVersion && t('models.runtimes.code', { version: r.codeVersion }),
                  t(r.online ? 'models.runtimes.since' : 'models.runtimes.lastSeen', { date: new Date(r.online ? r.registeredAt : r.lastSeenAt).toLocaleString(i18n.language) }),
                  r.calls !== null && t('models.runtimes.calls', { count: r.calls }),
                ].filter(Boolean).join(' · ')}
              </p>
            </li>
          ))}
        </ul>
      )}
      {model.hasRuntimes && <p className="text-xs text-muted-foreground">{t('models.runtimes.declared')}</p>}
      {model.canEdit ? (
        <div className="space-y-1">
          <label className="flex cursor-pointer items-start gap-2 text-sm">
            <input type="checkbox" className="mt-0.5 accent-primary" checked={model.allowExternalRuntimes} disabled={allow.isPending} onChange={(e) => allow.mutate(e.target.checked)} />
            <span>
              <span className="font-medium">{t('models.runtimes.allowExternal')}</span>
              <span className="block text-xs text-muted-foreground">{t('models.runtimes.allowExternalHint')}</span>
            </span>
          </label>
          <ErrorNotice error={allow.error} />
        </div>
      ) : model.allowExternalRuntimes && <p className="text-xs text-muted-foreground">{t('models.runtimes.externalAllowed')}</p>}
    </section>
  )
}
