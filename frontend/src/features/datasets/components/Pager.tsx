import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Button } from '@/components/ui/button'

/** Previous and next, `page / pages` and the range shown (`13–24 of 30`): nothing when everything fits on one page. `page` starts at 0. */
export function Pager({ total, pageSize, page, onPage }: { total: number; pageSize: number; page: number; onPage: (page: number) => void }) {
  const { t } = useTranslation()
  const pages = Math.ceil(total / pageSize)
  if (pages <= 1) return null
  const current = Math.min(page, pages - 1)
  const from = current * pageSize
  return (
    <div className="flex items-center justify-between text-sm text-muted-foreground">
      <span>{t('datasets.pager.shown', { from: from + 1, to: Math.min(total, from + pageSize), total })}</span>
      <div className="flex items-center gap-1">
        <Button size="icon" variant="outline" disabled={current === 0} onClick={() => onPage(current - 1)} aria-label={t('datasets.pager.prev')}><ChevronLeft /></Button>
        <span className="px-2">{current + 1} / {pages}</span>
        <Button size="icon" variant="outline" disabled={current >= pages - 1} onClick={() => onPage(current + 1)} aria-label={t('datasets.pager.next')}><ChevronRight /></Button>
      </div>
    </div>
  )
}
