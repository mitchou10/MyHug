import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { TrainedOnDataset } from '../types'
import { keys } from './keys'
import { toTrainedOnDataset } from './mappers'
import type { WireTrainedOnDataset } from './wire'

/** The versions of models trained on a dataset, among those the reader may see. */
export function useModelsTrainedOn(owner: string, name: string) {
  return useQuery({
    queryKey: keys.trainedOnDataset(owner, name),
    queryFn: async (): Promise<TrainedOnDataset[]> =>
      (await api<WireTrainedOnDataset[]>(`/api/datasets/${encodeURIComponent(owner)}/${encodeURIComponent(name)}/models`)).map(toTrainedOnDataset),
  })
}
