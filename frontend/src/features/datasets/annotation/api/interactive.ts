import { useMutation, useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { components } from '@/lib/schema'

type S = components['schemas']

/** What the person points at: clicks (on the object, or off it) and/or a box, as fractions of the image. */
export interface ApiPrompt { points: { x: number; y: number; positive: boolean }[]; box?: [number, number, number, number]; labelId?: string }
export interface ApiOutline { points: [number, number][]; labelId: string | null; preannotator: string }

const taskOf = (taskId: string) => `/api/tasks/${encodeURIComponent(taskId)}`

/** Whether a preannotator that is there could outline from a click now: the tool of the editor is shown only then. */
export function useInteractive(taskId: string, enabled: boolean) {
  return useQuery({
    queryKey: ['tasks', 'interactive', taskId],
    queryFn: async () => (await api<S['InteractiveOut']>(`${taskOf(taskId)}/interactive`)).available,
    enabled,
    refetchInterval: 60_000,
  })
}

/** A polygon for a click or a box. It is a draft, not a proposal: nothing is stored until the person validates a shape. */
export function useOutline(taskId: string, split: string, rowIndex: number) {
  return useMutation({
    mutationFn: async (prompt: ApiPrompt): Promise<ApiOutline> => {
      const wire = await api<S['SuggestOut']>(`${taskOf(taskId)}/rows/${encodeURIComponent(split)}/${rowIndex}/suggest`, {
        json: { points: prompt.points, box: prompt.box ?? null, label_id: prompt.labelId ?? null },
        method: 'POST',
      })
      return { points: wire.points.map(([x, y]) => [x, y] as [number, number]), labelId: wire.label_id, preannotator: wire.preannotator }
    },
  })
}
