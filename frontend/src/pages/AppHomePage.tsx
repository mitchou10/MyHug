import { ArrowRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useCurrentUser } from '@/auth/AuthProvider'
import { Card, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Container } from '@/components/Container'
import { APP_NAV } from '@/layouts/appNav'

/** Where a user lands after signing in: a word of welcome, and a card for each page of the sidebar with what it is for. */
export function AppHomePage() {
  const { t } = useTranslation()
  const { user } = useCurrentUser()

  return (
    <Container className="max-w-5xl py-10">
      <h1 className="text-3xl font-semibold">{t('appHome.welcome', { name: user?.name || user?.username })}</h1>
      <p className="mt-3 max-w-2xl text-muted-foreground">{t('appHome.intro')}</p>
      <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {APP_NAV.filter((entry) => entry.key !== 'home').map(({ key, to, icon: Icon }) => (
          <Link key={key} to={to} className="group rounded-xl focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
            <Card className="h-full transition-colors group-hover:bg-muted/40">
              <CardHeader>
                <Icon className="mb-2 size-6 text-primary" aria-hidden />
                <CardTitle className="flex items-center justify-between text-base">
                  {t(`appNav.${key}`)}
                  <ArrowRight className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5" aria-hidden />
                </CardTitle>
                <CardDescription>{t(`appHome.cards.${key}`)}</CardDescription>
              </CardHeader>
            </Card>
          </Link>
        ))}
      </div>
    </Container>
  )
}
