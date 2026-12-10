import { Box, ClipboardList, Database, KeyRound, Library, Home, Inbox, type LucideIcon } from 'lucide-react'

interface NavEntry {
  /** The translation `appNav.<key>`. */
  key: string
  to: string
  icon: LucideIcon
}

/** Entries of the sidebar for everybody. */
export const APP_NAV: NavEntry[] = [
  { key: 'home', to: '/app', icon: Home },
  { key: 'datasets', to: '/datasets', icon: Database },
  { key: 'annotations', to: '/annotations', icon: ClipboardList },
  { key: 'models', to: '/models', icon: Box },
  { key: 'collections', to: '/collections', icon: Library },
  { key: 'tokens', to: '/tokens', icon: KeyRound },
]

/** Entries of the "Administration" group of the profile menu (not of the sidebar, which stays light): admins only. */
export const ADMIN_NAV: NavEntry[] = [{ key: 'adminFeedback', to: '/admin/feedback', icon: Inbox }]
