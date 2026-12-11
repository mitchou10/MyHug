import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useContactUrl } from '@/lib/config'

/** A link to the contact page, only when the deployment gives an address to reach the team (CONTACT_URL). */
export function ContactLink() {
  const { t } = useTranslation()
  if (!useContactUrl()) return null

  return (
    <Link to="/contact" className="hover:text-foreground">
      {t('contact.link')}
    </Link>
  )
}
