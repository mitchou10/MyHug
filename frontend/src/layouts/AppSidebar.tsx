import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router'
import { BuyMeACoffee } from '@/components/BuyMeACoffee'
import { UserMenu } from '@/components/UserMenu'
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
} from '@/components/ui/sidebar'
import { APP_NAV } from './appNav'

/** Brand on top, navigation in the middle, profile at the bottom. */
export function AppSidebar() {
  const { t } = useTranslation()
  const { pathname } = useLocation()

  return (
    <Sidebar>
      <SidebarHeader>
        <Link to="/app" className="px-2 py-1.5 text-lg font-semibold">
          {t('app.title')}
        </Link>
      </SidebarHeader>

      <SidebarContent>
        <NavGroup entries={APP_NAV} pathname={pathname} />
      </SidebarContent>

      <SidebarFooter>
        <BuyMeACoffee className="mx-2" />
        <UserMenu />
      </SidebarFooter>
    </Sidebar>
  )
}

function NavGroup({ entries, pathname }: { entries: typeof APP_NAV; pathname: string }) {
  const { t } = useTranslation()

  return (
    <SidebarGroup>
      <SidebarGroupContent>
        <SidebarMenu>
          {entries.map(({ key, to, icon: Icon }) => (
            <SidebarMenuItem key={key}>
              <SidebarMenuButton render={<Link to={to} />} isActive={pathname === to}>
                <Icon aria-hidden />
                {t(`appNav.${key}`)}
              </SidebarMenuButton>
            </SidebarMenuItem>
          ))}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  )
}
