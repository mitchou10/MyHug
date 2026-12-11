import { ExternalLink } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Section } from '@/components/Section'
import { buttonVariants } from '@/components/ui/button'
import { useContactUrl } from '@/lib/config'

/** Where to reach the team: a few words and a link to the address the deployment gives (CONTACT_URL). */
export function ContactPage() {
  const { t } = useTranslation()
  const url = useContactUrl()

  return (
    <Section className="mx-auto max-w-2xl text-center">
      <h1 className="text-3xl font-semibold">{t('contact.title')}</h1>
      <p className="mt-3 text-muted-foreground">{url ? t('contact.intro') : t('contact.none')}</p>
      {url && (
        <a href={url} target="_blank" rel="noreferrer" className={`${buttonVariants({ size: 'lg' })} mt-8`}>
          {t('contact.open')}
          <ExternalLink aria-hidden />
        </a>
      )}
    </Section>
  )
}
