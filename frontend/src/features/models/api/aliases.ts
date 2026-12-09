import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { Alias, AliasMove, Model } from '../types'
import { base, keys } from './keys'
import type { WireAlias, WireAliasMove } from './wire'

const toAlias = (a: WireAlias): Alias => ({ name: a.name, version: a.version, automatic: a.automatic, setBy: a.set_by_username ?? null, setAt: a.set_at ?? null })
const toMove = (m: WireAliasMove): AliasMove => ({ alias: m.alias, action: m.action as AliasMove['action'], from: m.from_version ?? null, to: m.to_version ?? null, by: m.moved_by_username, at: m.moved_at })

/** The aliases of a model (`latest` first), and the history of their moves. */
export function useAliases(model: Pick<Model, 'owner' | 'name'>) {
  return useQuery({
    queryKey: keys.aliases(model.owner, model.name),
    queryFn: async (): Promise<{ aliases: Alias[]; moves: AliasMove[] }> => {
      const [aliases, moves] = await Promise.all([
        api<WireAlias[]>(`${base(model.owner, model.name)}/aliases`),
        api<WireAliasMove[]>(`${base(model.owner, model.name)}/aliases/moves?limit=20`),
      ])
      return { aliases: aliases.map(toAlias), moves: moves.map(toMove) }
    },
  })
}

export function useSetAlias(model: Pick<Model, 'owner' | 'name'>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ alias, version }: { alias: string; version: number }) =>
      api<WireAlias>(`${base(model.owner, model.name)}/aliases/${encodeURIComponent(alias)}`, { method: 'PUT', json: { version } }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.aliases(model.owner, model.name) }),
  })
}

export function useDeleteAlias(model: Pick<Model, 'owner' | 'name'>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (alias: string) => api<void>(`${base(model.owner, model.name)}/aliases/${encodeURIComponent(alias)}`, { method: 'DELETE' }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.aliases(model.owner, model.name) }),
  })
}
