import { useTranslation } from 'react-i18next'
import { useDeploymentConfig } from '@/lib/config'
import { cn } from '@/lib/utils'

/** A "Buy me a coffee" button, only when the deployment gives a page for it (BUYMEACOFFEE_SLUG). */
export function BuyMeACoffee({ className }: { className?: string }) {
  const { t } = useTranslation()
  const slug = useDeploymentConfig().buyMeACoffee?.trim()
  if (!slug || !/^[\w-]+$/.test(slug)) return null

  const image = new URLSearchParams({
    text: 'Buy me a coffee',
    emoji: '',
    slug,
    button_colour: 'FFDD00',
    font_colour: '000000',
    font_family: 'Cookie',
    outline_colour: '000000',
    coffee_colour: 'ffffff',
  })
  return (
    <a href={`https://www.buymeacoffee.com/${slug}`} target="_blank" rel="noreferrer" className={cn('block w-fit', className)}>
      <img src={`https://img.buymeacoffee.com/button-api/?${image}`} alt={t('buyMeACoffee')} className="h-9 w-auto" />
    </a>
  )
}
