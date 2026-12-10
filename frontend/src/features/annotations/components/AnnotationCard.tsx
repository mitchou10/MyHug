import { CircleCheck, CircleDashed, CircleDot, Lock, Users } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { formatCount } from '@/features/datasets/format'
import type { AnnotationEntry, AnnotationStatus } from '../types'

const ICONS = { todo: CircleDashed, doing: CircleDot, done: CircleCheck, closed: Lock } satisfies Record<AnnotationStatus, unknown>

/** A task of annotation: where it is, how far the person got, and a link that opens it. */
export function AnnotationCard({ entry }: { entry: AnnotationEntry }) {
  const { t } = useTranslation()
  const { task, total, mineSubmitted, annotators, status } = entry
  const Icon = ICONS[status]
  return (
    <Card className="relative transition-colors hover:bg-muted/40">
      <CardHeader>
        {/* The whole card opens the task (a stretched link): the link to the dataset stays above it. */}
        <CardTitle className="flex items-center justify-between gap-2">
          <Link to={`/datasets/${task.dataset}/annotate/${task.id}`} className="truncate after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-ring">{task.name}</Link>
          <Badge variant={status === 'done' ? 'default' : 'secondary'} className="shrink-0"><Icon />{t(`annotations.status.${status}`)}</Badge>
        </CardTitle>
        <CardDescription className="relative z-10 flex flex-wrap items-center gap-x-2">
          <Link to={`/datasets/${task.dataset}`} className="underline-offset-2 hover:underline">{task.dataset}</Link>
          <span>·</span>
          <span>{t(`datasets.annotation.tasks.${task.type}.title`)}</span>
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-2">
        <div role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={mineSubmitted} aria-label={t('annotations.progress', { done: formatCount(mineSubmitted), total: formatCount(total) })} className="h-2 overflow-hidden rounded-full bg-muted">
          <div className="h-full bg-primary" style={{ width: `${total ? Math.min(100, (mineSubmitted / total) * 100) : 0}%` }} />
        </div>
        <p className="flex items-center justify-between text-xs text-muted-foreground">
          <span>{t('annotations.progress', { done: formatCount(mineSubmitted), total: formatCount(total) })}</span>
          <span className="flex items-center gap-1"><Users className="size-3" />{t('annotations.by', { user: task.createdByUsername, count: annotators })}</span>
        </p>
      </CardContent>
    </Card>
  )
}
