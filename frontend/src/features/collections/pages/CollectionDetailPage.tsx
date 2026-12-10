import { ArrowDown, ArrowLeft, ArrowUp, Heart, Lock, Pencil, Plus, Trash2, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'
import { Container } from '@/components/Container'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { DatasetCard } from '@/features/datasets/components/DatasetCard'
import { formatCount } from '@/features/datasets/format'
import { useDataset } from '@/features/datasets/api/datasets'
import { ModelCard } from '@/features/models/components/ModelCard'
import { useModel } from '@/features/models/api/models'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { AddItemsDialog } from '../components/AddItemsDialog'
import { NewCollectionDialog } from '../components/NewCollectionDialog'
import { useChangeItem, useCollection, useDeleteCollection, useLikeCollection, useRemoveItem } from '../api/collections'
import type { Collection } from '../types'

function Missing({ reference }: { reference: string }) {
  const { t } = useTranslation()
  return <div className="rounded-xl border border-dashed p-4 text-sm text-muted-foreground">{reference} · {t('collections.missing')}</div>
}

/** A model of a collection, asked of the API: one that is private (or gone) is shown as missing, never as forbidden. */
function ModelItem({ owner, name, reference }: { owner: string; name: string; reference: string }) {
  const model = useModel(owner, name)
  if (model.data) return <ModelCard model={model.data} />
  return model.isPending ? <div className="h-40 animate-pulse rounded-xl bg-muted" /> : <Missing reference={reference} />
}

/** A dataset of a collection, asked of the API: one that is private (or gone) is shown as missing, never as forbidden. */
function DatasetItem({ owner, name, reference }: { owner: string; name: string; reference: string }) {
  const dataset = useDataset(owner, name)
  if (dataset.data) return <DatasetCard dataset={dataset.data} />
  return dataset.isPending ? <div className="h-40 animate-pulse rounded-xl bg-muted" /> : <Missing reference={reference} />
}

/** One collection: what its author gathered and why. The author can edit it, reorder it and write a note on each item. */
export function CollectionDetailPage() {
  const { owner, slug } = useParams()
  const found = useCollection(owner, slug)
  if (found.isPending) return null
  if (!found.data) return <NotFoundPage />
  return <CollectionView c={found.data} />
}

function CollectionView({ c }: { c: Collection }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [editing, setEditing] = useState(false)
  const [adding, setAdding] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const like = useLikeCollection(c)
  const remove = useDeleteCollection(c)
  const take = useRemoveItem(c)
  const change = useChangeItem(c)
  const mine = c.canEdit

  return (
    <Container className="max-w-6xl py-6">
      <Link to="/collections" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" />{t('collections.back')}</Link>
      <div className="mt-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold">{c.title}</h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <span>{c.owner}</span><span>·</span><span>{c.updatedAt}</span>
            {c.visibility === 'private' && <Badge variant="outline"><Lock />{t('models.private')}</Badge>}
          </div>
          {c.description && <p className="mt-3 max-w-3xl">{c.description}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant={c.liked ? 'default' : 'outline'} aria-pressed={c.liked} disabled={like.isPending} onClick={() => like.mutate(!c.liked)}><Heart />{formatCount(c.likes)}</Button>
          {mine && (
            <>
              <Button variant="outline" onClick={() => setAdding(true)}><Plus />{t('collections.addItems')}</Button>
              <Button variant="outline" onClick={() => setEditing(true)}><Pencil />{t('collections.edit')}</Button>
              {confirming
                ? <Button variant="destructive" onClick={() => remove.mutate(undefined, { onSuccess: () => navigate('/collections') })}>{t('datasets.annotation.pre.dialog.confirmDelete')}</Button>
                : <Button variant="ghost" onClick={() => setConfirming(true)} onBlur={() => setConfirming(false)}><Trash2 />{t('datasets.annotation.pre.dialog.delete')}</Button>}
            </>
          )}
        </div>
      </div>

      {!c.items.length && <p className="mt-10 rounded-lg border border-dashed py-10 text-center text-muted-foreground">{t('collections.empty')}</p>}

      <div className="mt-8 grid gap-6 sm:grid-cols-2 xl:grid-cols-3">
        {c.items.map((item, i) => {
          const [o, n] = item.ref.split('/')
          return (
            <div key={`${item.type}:${item.ref}`} className="space-y-2">
              {item.type === 'dataset' ? <DatasetItem owner={o} name={n} reference={item.ref} /> : <ModelItem owner={o} name={n} reference={item.ref} />}
              {mine ? (
                <div className="flex items-center gap-1">
                  <Input className="h-8" aria-label={t('collections.note')} placeholder={t('collections.note')} defaultValue={item.note ?? ''} onBlur={(e) => e.target.value.trim() !== item.note && change.mutate({ type: item.type, ref: item.ref, note: e.target.value.trim() })} />
                  <Button size="icon" variant="ghost" aria-label={t('collections.up')} disabled={i === 0} onClick={() => change.mutate({ type: item.type, ref: item.ref, position: i - 1 })}><ArrowUp /></Button>
                  <Button size="icon" variant="ghost" aria-label={t('collections.down')} disabled={i === c.items.length - 1} onClick={() => change.mutate({ type: item.type, ref: item.ref, position: i + 1 })}><ArrowDown /></Button>
                  <Button size="icon" variant="ghost" aria-label={t('collections.remove')} onClick={() => take.mutate({ type: item.type, ref: item.ref })}><X /></Button>
                </div>
              ) : item.note ? <p className="px-1 text-sm text-muted-foreground italic">{item.note}</p> : null}
            </div>
          )
        })}
      </div>
      {editing && <NewCollectionDialog open collection={c} onOpenChange={(o) => !o && setEditing(false)} />}
      {adding && <AddItemsDialog collection={c} open onOpenChange={(o) => !o && setAdding(false)} />}
    </Container>
  )
}
