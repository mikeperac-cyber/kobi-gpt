import { Link, NavLink } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../../auth/AuthContext'
import LanguageSwitch from '../LanguageSwitch'
import { ADMIN_LINKS } from './menu'
import { onTeal, onTealActive, useSignOut } from './shared'

export function Logo({ className = '' }: { className?: string }) {
  return (
    <Link to="/" className={`font-serif font-semibold text-lg text-white min-h-11 inline-flex items-center outline-white focus-visible:outline-white ${className}`}>
      KOB<span className="text-logo">İ</span>-GPT
    </Link>
  )
}

/** Teal top bar. `bare`: sign-in and setup screens, with language and account links. Otherwise phone-only: logo and the menu button. */
export default function TopBar({ bare = false, onOpenMenu }: { bare?: boolean; onOpenMenu?: () => void }) {
  const { t } = useTranslation()
  const { user } = useAuth()
  const signOut = useSignOut()
  const link = ({ isActive }: { isActive: boolean }) => `${onTeal} ${isActive ? onTealActive : ''}`
  return (
    <header className={`bg-deep ${bare ? '' : 'md:hidden'}`}>
      <div className="max-w-5xl mx-auto px-4 py-1 flex flex-wrap items-center justify-between gap-x-2">
        <Logo />
        {bare ? (
          <div className="flex flex-wrap items-center gap-x-1">
            <LanguageSwitch onDark />
            {user?.is_admin && ADMIN_LINKS.map(([to, k]) => <NavLink key={to} to={to} className={link}>{t(k)}</NavLink>)}
            {user && <NavLink to="/account" className={link}>{t('nav.account')}</NavLink>}
            {user && <button type="button" onClick={signOut} className={onTeal}>{t('auth.logout')}</button>}
          </div>
        ) : (
          <button type="button" onClick={onOpenMenu} aria-label={t('menu.openMenu')} className={`${onTeal} text-xl`}>
            <span aria-hidden>☰</span>
          </button>
        )}
      </div>
    </header>
  )
}
