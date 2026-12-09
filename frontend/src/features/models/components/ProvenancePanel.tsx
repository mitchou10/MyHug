import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { Badge } from '@/components/ui/badge'
import type { Provenance } from '../types'

const seconds = (n: number) => (n < 90 ? `${Math.round(n)} s` : n < 5400 ? `${Math.round(n / 60)} min` : `${(n / 3600).toFixed(1)} h`)

/**
 * Where a version made by a training comes from. What the platform counted (the dataset and its version, the rows, how
 * they were held out, the hyperparameters, the trainer) is apart from what the trainer says of its run, which the platform
 * could not see: the time, the hardware and the energy are marked as declared.
 */
export function ProvenancePanel({ provenance: p }: { provenance: Provenance }) {
  const { t } = useTranslation()
  const held = p.holdout.split ? t('models.provenance.heldSplit', { split: p.holdout.split }) : t('models.provenance.heldFraction', { pct: Math.round((p.holdout.fraction ?? 0) * 100), seed: p.holdout.seed ?? 0 })
  const hardware = p.declared.hardware
  const params = Object.entries(p.params)
  return (
    <details className="text-xs" data-testid="provenance">
      <summary className="cursor-pointer text-muted-foreground">{t('models.provenance.title')}</summary>
      <dl className="mt-1.5 grid grid-cols-[max-content_1fr] gap-x-3 gap-y-1">
        <dt className="text-muted-foreground">{t('models.provenance.dataset')}</dt>
        <dd><Link className="underline underline-offset-2" to={`/datasets/${p.dataset}`}>{p.dataset}</Link>{p.datasetVersion !== null && ` · v${p.datasetVersion}`}</dd>
        <dt className="text-muted-foreground">{t('models.provenance.rows')}</dt>
        <dd>{t('models.provenance.rowsOf', { train: p.trainRows, held: p.heldOutRows })} · {held}</dd>
        <dt className="text-muted-foreground">{t('models.provenance.trainer')}</dt>
        <dd>{p.trainer}{p.trainerVersion && ` ${p.trainerVersion}`}</dd>
        <dt className="text-muted-foreground">{t('models.provenance.params')}</dt>
        <dd>{params.length ? params.map(([k, v]) => `${k} = ${String(v)}`).join(', ') : '—'}</dd>
        <dt className="text-muted-foreground">{t('models.provenance.job')}</dt>
        <dd className="font-mono">{p.trainingJob}</dd>
        {(p.declared.seconds !== undefined || hardware || p.declared.energyKwh !== undefined) && (
          <>
            <dt className="text-muted-foreground">{t('models.provenance.run')} <Badge variant="outline" title={t('models.provenance.declaredHint')}>{t('models.provenance.declared')}</Badge></dt>
            <dd>
              {[
                p.declared.seconds !== undefined && t('models.provenance.time', { time: seconds(p.declared.seconds) }),
                hardware && [hardware.device.toUpperCase(), ...hardware.gpus.map((g) => g.name), hardware.cpu].filter(Boolean).join(' · '),
                p.declared.energyKwh !== undefined && t('models.provenance.energy', { kwh: p.declared.energyKwh.toFixed(3) }),
              ].filter(Boolean).join(' — ')}
            </dd>
          </>
        )}
      </dl>
    </details>
  )
}
