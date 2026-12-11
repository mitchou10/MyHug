import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

/** The deployment's choices, served by nginx at start (public/config.json in development). */
async function readConfig(): Promise<{ buyMeACoffee?: string }> {
  try {
    const response = await fetch('/config.json')
    if (!response.ok) return {}
    return (await response.json()) as { buyMeACoffee?: string }
  } catch {
    return {}
  }
}

/** A "Buy me a coffee" button, only when the deployment gives a page for it (BUYMEACOFFEE_SLUG). */
export function BuyMeACoffee() {
  const { t } = useTranslation()
  const { data } = useQuery({ queryKey: ['config'], queryFn: readConfig, staleTime: Infinity })
  const slug = data?.buyMeACoffee?.trim()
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
    <a href={`https://www.buymeacoffee.com/${slug}`} target="_blank" rel="noreferrer" className="hidden sm:block">
      <img src={`https://img.buymeacoffee.com/button-api/?${image}`} alt={t('buyMeACoffee')} className="h-9 w-auto" />
    </a>
  )
}
