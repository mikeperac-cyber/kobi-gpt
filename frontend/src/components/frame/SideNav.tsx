import { NavLink } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../../auth/AuthContext'
import LanguageSwitch from '../LanguageSwitch'
import { ADMIN_LINKS, MENU } from './menu'
import { Logo } from './TopBar'
import { countKey, onTeal, onTealActive, useSignOut } from './shared'

/** Grouped menu on deep teal, from `md` up. The footer holds the account area and the one language switch. */
export default function SideNav({ counts, companyName }: { counts: { leads: number; approvals: number }; companyName: string }) {
  const { t } = useTranslation()
  const { user } = useAuth()
  const signOut = useSignOut()
  const link = ({ isActive }: { isActive: boolean }) => `${onTeal} ${isActive ? onTealActive : ''}`
  return (
    <aside className="hidden md:flex fixed inset-y-0 left-0 z-30 w-60 flex-col bg-deep px-3 py-2">
      <Logo className="px-3" />
      <nav aria-label={t('nav.main')} className="mt-1 min-h-0 flex-1 overflow-y-auto">
        {MENU.map((g) => (
          <div key={g.group ?? 'home'} className="mb-1.5">
            {g.group && <p className="px-3 pt-1 pb-0.5 text-xs font-semibold uppercase tracking-wide text-[#8FB3B0]">{t(g.group)}</p>}
            {g.items.map((it) => {
              const n = it.count ? counts[it.count] : 0
              return (
                <NavLink key={it.to} to={it.to} end={it.to === '/'} className={(s) => `${link(s)} w-full justify-between gap-2`}>
                  <span className="min-w-0">{t(it.key)}</span>
                  {n > 0 && <span aria-label={t(countKey(it.count!), { count: n })} className="shrink-0 rounded-full bg-accent px-2 text-xs font-semibold leading-5 text-white">{n}</span>}
                </NavLink>
              )
            })}
          </div>
        ))}
      </nav>
      <div className="shrink-0 border-t border-white/15 pt-1">
        <p className="px-3 py-0.5 text-sm font-semibold text-white truncate" title={companyName || user?.name}>{companyName || user?.name}</p>
        {user?.is_admin && ADMIN_LINKS.map(([to, k]) => <NavLink key={to} to={to} className={link}>{t(k)}</NavLink>)}
        <NavLink to="/account" className={link}>{t('nav.account')}</NavLink>
        <div className="flex items-center justify-between">
          <LanguageSwitch onDark />
          <button type="button" onClick={signOut} className={onTeal}>{t('auth.logout')}</button>
        </div>
      </div>
    </aside>
  )
}
