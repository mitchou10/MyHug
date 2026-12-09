import { useTranslation } from 'react-i18next'
import type { Contract, ContractField } from '../types'

const shape = (f: ContractField) => (f.shape ? `[${f.shape.map((d) => d ?? '?').join(', ')}]` : '')

function Fields({ fields }: { fields: ContractField[] }) {
  if (!fields.length) return <span>—</span>
  return (
    <ul className="space-y-0.5">
      {fields.map((f) => (
        <li key={f.name}>
          <span className="font-mono">{f.name}</span>: {f.kind} {shape(f)}
          {f.columns && <span className="text-muted-foreground"> ({f.columns.map((c) => `${c.name}: ${c.type}`).join(', ')})</span>}
          {f.note && <span className="text-muted-foreground"> · {f.note}</span>}
        </li>
      ))}
    </ul>
  )
}

/** What a version takes, what it gives and what can be set when calling it: a table, not tags. Frozen with the version. */
export function ContractPanel({ contract, hyperparameters }: { contract: Contract | null; hyperparameters: Record<string, unknown> | null }) {
  const { t } = useTranslation()
  const made = hyperparameters ? Object.entries(hyperparameters) : []
  if (!contract && !made.length) return null
  const out = contract?.output
  return (
    <details className="text-xs" data-testid="contract">
      <summary className="cursor-pointer text-muted-foreground">{t('models.contract.title')}</summary>
      <dl className="mt-1.5 grid grid-cols-[max-content_1fr] gap-x-3 gap-y-1">
        {contract && (
          <>
            <dt className="text-muted-foreground">{t('models.contract.input')}</dt>
            <dd><Fields fields={contract.input} /></dd>
            <dt className="text-muted-foreground">{t('models.contract.output')}</dt>
            <dd className="space-y-0.5">
              {out?.task && <p>{t('models.contract.task')}: <span className="font-medium">{out.task}</span></p>}
              {out?.labels && <p>{t('models.contract.labels')}: {out.labels.join(', ')}</p>}
              {out?.value && <p>{t('models.contract.value')}: <Fields fields={[out.value]} /></p>}
              {!!out?.fields.length && <Fields fields={out.fields} />}
            </dd>
            <dt className="text-muted-foreground">{t('models.contract.params')}</dt>
            <dd>
              {contract.params.length ? (
                <ul className="space-y-0.5">
                  {contract.params.map((p) => (
                    <li key={p.name}>
                      <span className="font-mono">{p.name}</span>: {p.type}
                      {p.default !== null && ` = ${String(p.default)}`}
                      {(p.min !== null || p.max !== null) && ` [${p.min ?? '…'}, ${p.max ?? '…'}]`}
                      {p.description && <span className="text-muted-foreground"> · {p.description}</span>}
                    </li>
                  ))}
                </ul>
              ) : '—'}
            </dd>
          </>
        )}
        {made.length > 0 && (
          <>
            <dt className="text-muted-foreground">{t('models.contract.madeWith')}</dt>
            <dd>{made.map(([k, v]) => `${k} = ${String(v)}`).join(', ')}</dd>
          </>
        )}
      </dl>
    </details>
  )
}
