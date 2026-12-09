import type { ReactNode } from 'react'
import { NavLink } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { countKey } from './shared'

const svg = (d: ReactNode) => (
  <svg aria-hidden viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{d}</svg>
)
const SLOTS: { to: string; key: string; count?: 'leads' | 'approvals'; icon: ReactNode }[] = [
  { to: '/', key: 'menu.home', icon: svg(<path d="M3 11l9-8 9 8M5 10v10h14V10" />) },
  { to: '/products', key: 'menu.products', icon: svg(<path d="M3 7l9-4 9 4-9 4-9-4zM3 7v10l9 4 9-4V7M12 11v10" />) },
  { to: '/leads', key: 'menu.leads', count: 'leads', icon: svg(<path d="M16 20v-2a4 4 0 00-4-4H7a4 4 0 00-4 4v2M9.5 10a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM21 20v-2a4 4 0 00-3-3.9M16 3.1a3.5 3.5 0 010 6.8" />) },
  { to: '/approvals', key: 'menu.approvals', count: 'approvals', icon: svg(<path d="M12 21a9 9 0 100-18 9 9 0 000 18zM8 12l3 3 5-6" />) },
]
const slot = 'relative flex min-h-11 flex-1 flex-col items-center justify-center gap-0.5 px-1 py-1.5 text-[11px] leading-tight'

/** Phone-only main menu: four pages and "Daha", which opens the full menu sheet. */
export default function BottomBar({ counts, onMore, sheetOpen }: { counts: { leads: number; approvals: number }; onMore: () => void; sheetOpen: boolean }) {
  const { t } = useTranslation()
  return (
    <nav aria-label={t('nav.main')} className="md:hidden fixed inset-x-0 bottom-0 z-40 flex border-t border-line bg-white pb-[env(safe-area-inset-bottom)]">
      {SLOTS.map((s) => {
        const n = s.count ? counts[s.count] : 0
        return (
          <NavLink key={s.to} to={s.to} end={s.to === '/'} className={({ isActive }) => `${slot} ${isActive ? 'font-semibold text-deep' : 'text-muted'}`}>
            <span className="relative">
              {s.icon}
              {n > 0 && <span aria-label={t(countKey(s.count!), { count: n })} className="absolute -right-3 -top-1 rounded-full bg-accent px-1.5 text-[10px] font-semibold leading-4 text-white">{n}</span>}
            </span>
            <span className="max-w-full truncate">{t(s.key)}</span>
          </NavLink>
        )
      })}
      <button type="button" onClick={onMore} aria-haspopup="dialog" aria-expanded={sheetOpen} className={`${slot} text-muted`}>
        {svg(<path d="M5 12h.01M12 12h.01M19 12h.01" strokeWidth="3" />)}
        <span>{t('menu.more')}</span>
      </button>
    </nav>
  )
}
