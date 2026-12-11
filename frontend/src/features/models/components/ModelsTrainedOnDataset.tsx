import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useModelsTrainedOn } from '../api/trainedOn'

/** On a dataset's page: the models trained on it, those the reader may see. Nothing is shown when there are none. */
/** With `annotation`, only the models trained on the answers of that annotation (a task of the dataset). */
export function ModelsTrainedOnDataset({ owner, name, annotation }: { owner: string; name: string; annotation?: string }) {
  const { t } = useTranslation()
  const { data } = useModelsTrainedOn(owner, name, annotation)
  if (!data?.length) return null
  return (
    <section className="space-y-1.5" data-testid="models-trained-on">
      <h2 className="text-sm font-medium">{t(annotation ? 'models.trainedOn.modelsOfAnnotation' : 'models.trainedOn.models')}</h2>
      <ul className="divide-y rounded-lg border text-sm">
        {data.map((m) => (
          <li key={`${m.model}-${m.version}-${m.datasetVersion}-${m.role}`} className="flex flex-wrap items-center gap-x-3 px-3 py-2">
            <Link className="font-medium underline underline-offset-2" to={`/models/${m.model}`}>{m.model}</Link>
            {!annotation && m.annotation && <span className="text-muted-foreground">{t('models.trainedOn.annotation', { name: m.annotation })}</span>}
            <span className="font-mono">v{m.version}{m.label && ` · ${m.label}`}</span>
            <span className="text-muted-foreground">{m.datasetVersion !== null && t('models.trainedOn.onVersion', { version: m.datasetVersion })}{m.split && ` · ${t('models.trainedOn.split', { split: m.split })}`}{m.rows !== null && ` · ${t('models.trainedOn.rows', { count: m.rows })}`}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
