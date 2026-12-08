import { Boxes, Code, Database, Lock, Sparkles, Tags, type LucideIcon } from 'lucide-react'

/**
 * What the landing page says. The texts are in src/i18n/locales/*.json under `landing.features.<key>`:
 * add an entry here and its `title` / `description` in each language.
 */
export const FEATURES: { key: string; icon: LucideIcon }[] = [
  { key: 'datasets', icon: Database },
  { key: 'models', icon: Boxes },
  { key: 'annotation', icon: Tags },
  { key: 'preannotation', icon: Sparkles },
  { key: 'sdk', icon: Code },
  { key: 'control', icon: Lock },
]
