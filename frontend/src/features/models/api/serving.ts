import { useMutation, useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { ModelCall } from '../types'
import { base } from './keys'
import type { WireCall, WirePredict } from './wire'

/** How often a call that waits for a program, or is being answered, is asked about again. */
export const CALL_POLL_MS = 1_000

export interface Attempt {
  /** The input and what can be set, as the contract of the version asks; `version` absent: the latest. */
  input: unknown
  params?: Record<string, unknown>
  version?: number
}

const toCall = (c: WireCall): ModelCall => ({
  id: c.id, status: c.status as ModelCall['status'], version: c.version, output: c.output ?? null, error: c.error ?? null, tookMs: c.took_ms ?? null,
})

/**
 * Tries a model. The platform relays the input: to the program that serves it (the call waits in a queue, and the answer
 * is read again until it is there), or to the endpoint of the model. Gives the state of the call as it goes.
 */
export function useTry(owner: string, name: string) {
  const start = useMutation({
    mutationFn: async ({ input, params, version }: Attempt): Promise<ModelCall> => {
      const answer = await api<WirePredict | WireCall>(`${base(owner, name)}/predict`, {
        method: 'POST',
        json: { input, ...(params && Object.keys(params).length ? { params } : {}), ...(version ? { version } : {}) },
      })
      // 202: the call is not answered yet (a call); 200: the answer itself (a call too when a program gave it).
      if ('status' in answer) return toCall(answer)
      return { id: answer.call ?? '', status: 'done', version: answer.version ?? null, output: answer.output, error: null, tookMs: answer.took_ms }
    },
  })
  const waiting = start.data && start.data.id && (start.data.status === 'queued' || start.data.status === 'running')
  const call = useQuery({
    queryKey: ['models', 'call', owner, name, start.data?.id ?? ''],
    queryFn: async () => toCall(await api<WireCall>(`${base(owner, name)}/calls/${start.data!.id}`)),
    enabled: !!waiting,
    refetchInterval: (query) => (query.state.data && (query.state.data.status === 'done' || query.state.data.status === 'failed') ? false : CALL_POLL_MS),
    retry: false,
  })
  const latest = call.data ?? start.data
  return {
    start: start.mutate,
    reset: start.reset,
    call: latest ?? null,
    isStarting: start.isPending,
    error: start.error ?? call.error,
  }
}
