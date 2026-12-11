import { Check, Copy } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'

function CodeBlock({ code }: { code: string }) {
  const { t } = useTranslation()
  const [copied, setCopied] = useState(false)
  const copy = () => {
    void navigator.clipboard?.writeText(code).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    })
  }
  return (
    <div className="relative">
      <pre className="overflow-x-auto rounded-lg border bg-muted/50 p-3 pr-12 text-xs leading-relaxed"><code>{code}</code></pre>
      <Button type="button" size="icon-sm" variant="ghost" className="absolute top-1.5 right-1.5" aria-label={t('howTo.copy')} onClick={copy}>
        {copied ? <Check /> : <Copy />}
      </Button>
    </div>
  )
}

interface CreateByApiDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  intro: string
  /** What the curl call and the SDK example do, and what is left to choose. */
  curlText: string
  sdkText: string
  /** The two examples, with the address of the platform in them. */
  curl: string
  sdk: string
}

/**
 * Some things are made from code, with an access token, not from a form (their files are too many and too big): this says how,
 * with curl and with the Python SDK. It makes nothing.
 */
export function CreateByApiDialog({ open, onOpenChange, title, intro, curlText, sdkText, curl, sdk }: CreateByApiDialogProps) {
  const { t } = useTranslation()

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{intro}</DialogDescription>
        </DialogHeader>
        <div className="max-h-[60vh] space-y-5 overflow-y-auto pr-1 text-sm">
          <section className="space-y-2">
            <h3 className="font-medium">{t('howTo.tokenTitle')}</h3>
            <p className="text-muted-foreground">{t('howTo.tokenText')}</p>
            <Button variant="outline" size="sm" render={<Link to="/tokens" onClick={() => onOpenChange(false)} />}>{t('howTo.tokenLink')}</Button>
          </section>
          <section className="space-y-2">
            <h3 className="font-medium">{t('howTo.curlTitle')}</h3>
            <p className="text-muted-foreground">{curlText}</p>
            <CodeBlock code={curl} />
          </section>
          <section className="space-y-2">
            <h3 className="font-medium">{t('howTo.sdkTitle')}</h3>
            <p className="text-muted-foreground">{sdkText}</p>
            <CodeBlock code={sdk} />
          </section>
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>{t('howTo.close')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
