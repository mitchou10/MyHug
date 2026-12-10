import { Library, Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useCurrentUser } from '@/auth/AuthProvider'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { useAddItem, useCollectionList, useCreateCollection, useRemoveItem } from '../api/collections'
import type { Collection, ItemType } from '../types'

function Row({ collection: c, type, reference, on }: { collection: Collection; type: ItemType; reference: string; on: boolean }) {
  const { t } = useTranslation()
  const add = useAddItem(c)
  const remove = useRemoveItem(c)
  return (
    <li>
      <label className="flex cursor-pointer items-center gap-2.5 rounded-md border p-2.5 text-sm">
        <input type="checkbox" className="size-4 accent-primary" checked={on} disabled={add.isPending || remove.isPending} onChange={() => (on ? remove.mutate({ type, ref: reference }) : add.mutate({ type, ref: reference }))} />
        <span className="flex-1 truncate">{c.title}</span>
        {c.visibility === 'private' && <Badge variant="outline">{t('models.private')}</Badge>}
      </label>
    </li>
  )
}

/** "Add to a collection": ticks the collections of the user that hold this dataset or model, and creates one on the spot. */
export function AddToCollection({ type, reference }: { type: ItemType; reference: string }) {
  const { t } = useTranslation()
  const { user } = useCurrentUser()
  const [open, setOpen] = useState(false)
  const [title, setTitle] = useState('')
  const enabled = !!user
  const mine = useCollectionList({ q: '', sort: 'updated', owner: user?.username, limit: 50 }, enabled)
  const holding = useCollectionList({ q: '', sort: 'updated', owner: user?.username, holds: { type, ref: reference }, limit: 50 }, enabled)
  const create = useCreateCollection()
  const inIds = new Set(holding.items.map((c) => c.id))

  return (
    <>
      <Button variant="outline" onClick={() => setOpen(true)}><Library />{t('collections.add')}{inIds.size > 0 && <Badge variant="secondary" className="ml-1">{inIds.size}</Badge>}</Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{t('collections.addTitle')}</DialogTitle>
            <DialogDescription>{reference}</DialogDescription>
          </DialogHeader>
          <ul className="max-h-64 space-y-1.5 overflow-y-auto">
            {mine.items.map((c) => <Row key={c.id} collection={c} type={type} reference={reference} on={inIds.has(c.id)} />)}
            {!mine.isLoading && !mine.items.length && <li className="text-sm text-muted-foreground">{t('collections.none')}</li>}
          </ul>
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (title.trim()) create.mutate({ title, description: '', visibility: 'public', item: { type, ref: reference } }, { onSuccess: () => setTitle('') }) }}>
            <Input aria-label={t('collections.fields.title')} placeholder={t('collections.newInline')} value={title} onChange={(e) => setTitle(e.target.value)} />
            <Button type="submit" variant="outline" disabled={!title.trim() || create.isPending}><Plus />{t('datasets.annotation.create')}</Button>
          </form>
          {create.isError && <p role="alert" className="text-sm text-destructive">{create.error.message}</p>}
        </DialogContent>
      </Dialog>
    </>
  )
}
