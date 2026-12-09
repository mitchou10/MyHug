import { useTranslation } from 'react-i18next'
import { Badge } from '@/components/ui/badge'
import type { Headline } from '../types'
import { formatValue } from './EvaluationsSection'

/** The metric that stands as the summary of a version. A declared one is said to be: the platform did not compute it. */
export function HeadlineLine({ headline: h }: { headline: Headline }) {
  const { t } = useTranslation()
  return (
    <p className="flex items-center gap-2 text-xs" data-testid="headline">
      <span className="text-muted-foreground">{t(`models.metrics.${h.metric}`, { defaultValue: h.metric })}</span>
      <span className="font-mono font-semibold">{formatValue(h.value)}</span>
      <Badge variant={h.source === 'declared' ? 'outline' : 'secondary'}>{t(`models.eval.source.${h.source}`)}</Badge>
    </p>
  )
}
