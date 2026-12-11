import { useTranslation } from 'react-i18next'
import { CreateByApiDialog } from '@/components/CreateByApiDialog'

const curl = (origin: string) => `curl -X POST ${origin}/api/models \\
  -H "Authorization: Bearer mh_..." \\
  -H "Content-Type: application/json" \\
  -d '{
    "name": "my-model",
    "tasks": ["classification"],
    "inputs": ["text"],
    "license": "apache-2.0",
    "visibility": "public"
  }'`

const sdk = (origin: string) => `from myhug import Client

with Client("${origin}", token="mh_...") as client:
    model = client.models.create("my-model", tasks=["classification"], inputs=["text"])
    model.upload_version(
        ["model.safetensors"],
        code={"url": "https://github.com/me/my-model", "ref": "main"},
        message="v1",
        wait=True,
    )`

/** A model is made from code, with an access token: this says how. */
export function CreateModelDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation()
  const origin = window.location.origin
  return (
    <CreateByApiDialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('models.new')}
      intro={t('models.howTo.intro')}
      curlText={t('models.howTo.curlText')}
      sdkText={t('models.howTo.sdkText')}
      curl={curl(origin)}
      sdk={sdk(origin)}
    />
  )
}
