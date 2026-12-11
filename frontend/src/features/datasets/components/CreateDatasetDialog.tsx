import { useTranslation } from 'react-i18next'
import { CreateByApiDialog } from '@/components/CreateByApiDialog'

const curl = (origin: string) => `curl -X POST ${origin}/api/datasets \\
  -H "Authorization: Bearer mh_..." \\
  -H "Content-Type: application/json" \\
  -d '{
    "name": "my-dataset",
    "modality": "text",
    "license": "cc-by-4.0",
    "visibility": "public"
  }'`

const sdk = (origin: string) => `from myhug import Client

with Client("${origin}", token="mh_...") as client:
    dataset = client.datasets.create("my-dataset", modality="text")
    dataset.upload_folder("my-data/", wait=True)`

/** A dataset is made from code, with an access token: this says how. */
export function CreateDatasetDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation()
  const origin = window.location.origin
  return (
    <CreateByApiDialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('datasets.new')}
      intro={t('datasets.howTo.intro')}
      curlText={t('datasets.howTo.curlText')}
      sdkText={t('datasets.howTo.sdkText')}
      curl={curl(origin)}
      sdk={sdk(origin)}
    />
  )
}
