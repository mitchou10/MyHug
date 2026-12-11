import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import type { TrainedOn } from '../types'

/** The datasets a version was trained on: a link, its version, the split and the rows. A private one the reader may not see is not named. */
export function TrainedOnPanel({ links }: { links: TrainedOn[] }) {
  const { t } = useTranslation()
  if (!links.length) return null
  return (
    <details className="text-xs" data-testid="trained-on">
      <summary className="cursor-pointer text-muted-foreground">{t('models.trainedOn.title', { count: links.length })}</summary>
      <ul className="mt-1.5 space-y-1">
        {links.map((l, i) => (
          <li key={i} className="flex flex-wrap gap-x-2">
            {l.dataset ? <Link className="underline underline-offset-2" to={`/datasets/${l.dataset}`}>{l.dataset}</Link> : <span className="italic text-muted-foreground">{t('models.trainedOn.private')}</span>}
            {l.annotation && <span className="font-medium">{t('models.trainedOn.annotation', { name: l.annotation })}</span>}
            {l.version !== null && <span>v{l.version}</span>}
            {l.split && <span>{t('models.trainedOn.split', { split: l.split })}</span>}
            {l.rows !== null && <span>{t('models.trainedOn.rows', { count: l.rows })}</span>}
            <span className="text-muted-foreground">{t(`models.trainedOn.roles.${l.role}`, { defaultValue: l.role })}</span>
          </li>
        ))}
      </ul>
    </details>
  )
}
