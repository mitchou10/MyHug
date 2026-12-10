import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { Model, ModelRuntime } from '../types'
import { base, keys } from './keys'
import { toRuntime } from './mappers'
import type { WireModel, WireRuntime } from './wire'

/** How often the programs that serve a model are asked about again: a program that stops is offline a minute or two later. */
export const RUNTIMES_POLL_MS = 15_000

/** The programs that serve a model, with whether each is there. Asked again from time to time while the page is open. */
export function useRuntimes(model: Pick<Model, 'owner' | 'name' | 'hasRuntimes'>) {
  return useQuery({
    queryKey: keys.runtimes(model.owner, model.name),
    queryFn: async (): Promise<ModelRuntime[]> => (await api<WireRuntime[]>(`${base(model.owner, model.name)}/runtimes`)).map(toRuntime),
    enabled: model.hasRuntimes,
    refetchInterval: RUNTIMES_POLL_MS,
  })
}

/** Lets (or stops letting) the programs of other people serve the model: the inputs of the calls go to them. */
export function useAllowExternalRuntimes(model: Pick<Model, 'owner' | 'name'>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (allow: boolean) => api<WireModel>(base(model.owner, model.name), { method: 'PATCH', json: { allow_external_runtimes: allow } }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: keys.one(model.owner, model.name) })
      void client.invalidateQueries({ queryKey: keys.runtimes(model.owner, model.name) })
    },
  })
}
