import { Check, Sparkles, X } from 'lucide-react'
import { useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { ErrorNotice } from '@/components/ErrorNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { useAcceptProposal, useRejectProposal, useRuns } from './api/preannotations'
import type { ApiProposal, ApiTask } from './api/types'

/** The time since a screen was shown: how long a person took on a row, sent with the decision. */
function useStopwatch() {
  const start = useRef(Date.now())
  return () => Date.now() - start.current
}

/** Whether the proposals of a task are for this person to decide: they can answer, and the task is open. */
export const canDecide = (task: ApiTask) => task.canAnnotate && task.status === 'open'

/** Keep or reject a proposal: the server makes the answer (or the rejection) and the decision. */
function useDecision(task: ApiTask, proposal: ApiProposal) {
  const elapsed = useStopwatch()
  const accept = useAcceptProposal(task.id)
  const reject = useRejectProposal(task.id)
  return {
    accept: () => accept.mutate({ id: proposal.id, decisionMs: elapsed() }),
    reject: () => reject.mutate({ id: proposal.id, decisionMs: elapsed() }),
    busy: accept.isPending || reject.isPending,
    error: accept.error ?? reject.error,
  }
}

/**
 * Says that what is on screen was proposed by a model: nothing counts until a person validates it. The form below starts
 * from the proposal; correcting it and sending the answer is a validation too, and the server says which one it was.
 */
export function ApiProposalBanner({ task, proposal }: { task: ApiTask; proposal: ApiProposal }) {
  const { t } = useTranslation()
  const runs = useRuns(task.id)
  const run = runs.data?.find((r) => r.id === proposal.runId)
  const decision = useDecision(task, proposal)
  return (
    <div role="status" className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm">
      <Sparkles className="size-4 shrink-0 text-amber-600" />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{t('datasets.annotation.pre.title', { model: run ? `${run.preannotator ?? run.model} ${run.version}`.trim() : t('datasets.annotation.pre.aModel') })}</span>
          {proposal.confidence !== null && <Badge variant="outline">{t('datasets.annotation.pre.confidence', { n: Math.round(proposal.confidence * 100) })}</Badge>}
        </div>
        <p className="text-xs text-muted-foreground">{t('datasets.annotation.pre.hint')}</p>
        {!!run && Object.keys(run.params).length > 0 && (
          <p className="text-xs text-muted-foreground">{t('datasets.annotation.pre.paramsOfRun', { params: Object.entries(run.params).map(([k, v]) => `${k}=${String(v)}`).join(', ') })}</p>
        )}
        <ErrorNotice error={decision.error} className="text-xs text-destructive" />
      </div>
      <div className="flex gap-1.5">
        <Button size="sm" variant="outline" disabled={decision.busy} onClick={decision.reject}><X />{t('datasets.annotation.pre.reject')}</Button>
        <Button size="sm" disabled={decision.busy} onClick={decision.accept}><Check />{t('datasets.annotation.pre.accept')}</Button>
      </div>
    </div>
  )
}

/** The same, small, in the row of a table: keep the proposal, or reject it. */
export function ProposalButtons({ task, proposal, row }: { task: ApiTask; proposal: ApiProposal; row: number }) {
  const { t } = useTranslation()
  const decision = useDecision(task, proposal)
  return (
    <span className="inline-flex items-center gap-1" role="group" aria-label={t('datasets.annotation.pre.proposalOf', { n: row })}>
      <Sparkles className="size-3.5 text-amber-600" aria-hidden />
      <Button size="icon-sm" variant="outline" disabled={decision.busy} aria-label={t('datasets.annotation.pre.acceptOf', { n: row })} title={t('datasets.annotation.pre.accept')} onClick={decision.accept}><Check /></Button>
      <Button size="icon-sm" variant="outline" disabled={decision.busy} aria-label={t('datasets.annotation.pre.rejectOf', { n: row })} title={t('datasets.annotation.pre.reject')} onClick={decision.reject}><X /></Button>
      <ErrorNotice error={decision.error} className="text-xs text-destructive" />
    </span>
  )
}
