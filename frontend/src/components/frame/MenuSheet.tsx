import { useEffect, useRef, type RefObject } from 'react'
import { NavLink } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../../auth/AuthContext'
import LanguageSwitch from '../LanguageSwitch'
import { ADMIN_LINKS, MENU } from './menu'
import { countKey, useSignOut } from './shared'

const link = ({ isActive }: { isActive: boolean }) =>
  `min-h-11 px-3 flex items-center justify-between gap-2 rounded-md text-ink hover:bg-deep/5 ${isActive ? 'bg-deep/10 font-semibold' : ''}`

type Props = { open: boolean; opener: RefObject<HTMLElement | null>; onClose: () => void; counts: { leads: number; approvals: number } }

/** Phone sheet with the whole menu and the account area. Not mounted while closed. */
export default function MenuSheet({ open, ...p }: Props) {
  return open ? <Sheet {...p} /> : null
}

// focus goes in on mount and back to the opener on unmount
function Sheet({ onClose, counts, opener }: Omit<Props, 'open'>) {
  const { t } = useTranslation()
  const { user } = useAuth()
  const signOut = useSignOut()
  const panel = useRef<HTMLDivElement>(null)
  const closeBtn = useRef<HTMLButtonElement>(null)
  useEffect(() => { closeBtn.current?.focus() }, [])
  // `opener` was read at click time: the browser drops focus from the page the moment it goes inert. Passive cleanup runs after it is live again.
  useEffect(() => () => opener.current?.focus(), [opener])
  useEffect(() => {
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { document.body.style.overflow = prev }
  }, [])
  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') return onClose()
    if (e.key !== 'Tab') return
    // keep Tab inside the sheet
    const f = panel.current!.querySelectorAll<HTMLElement>('a[href], button')
    const [first, last] = [f[0], f[f.length - 1]]
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus() }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus() }
  }
  return (
    <div className="fixed inset-0 z-50 flex items-end bg-ink/60 md:hidden" onClick={onClose} onKeyDown={onKeyDown}>
      <div ref={panel} role="dialog" aria-modal="true" aria-label={t('menu.more')} onClick={(e) => e.stopPropagation()}
        className="max-h-[90vh] w-full overflow-y-auto overscroll-contain rounded-t-xl bg-cream px-3 pb-[max(1rem,env(safe-area-inset-bottom))] pt-2">
        <div className="flex items-center justify-between px-3">
          <h2 className="text-lg font-semibold">{t('menu.more')}</h2>
          <button ref={closeBtn} type="button" onClick={onClose} aria-label={t('menu.close')} className="min-h-11 min-w-11 rounded-md text-deep"><span aria-hidden>✕</span></button>
        </div>
        {MENU.map((g) => (
          <div key={g.group ?? 'home'} className="mb-1">
            {g.group && <p className="px-3 pt-2 pb-0.5 text-xs font-semibold uppercase tracking-wide text-muted">{t(g.group)}</p>}
            {g.items.map((it) => {
              const n = it.count ? counts[it.count] : 0
              return (
                <NavLink key={it.to} to={it.to} end={it.to === '/'} onClick={onClose} className={link}>
                  <span className="min-w-0">{t(it.key)}</span>
                  {n > 0 && <span aria-label={t(countKey(it.count!), { count: n })} className="shrink-0 rounded-full bg-accent px-2 text-xs font-semibold leading-5 text-white">{n}</span>}
                </NavLink>
              )
            })}
          </div>
        ))}
        <div className="mt-1 border-t border-line pt-1">
          {user?.is_admin && ADMIN_LINKS.map(([to, k]) => <NavLink key={to} to={to} onClick={onClose} className={link}>{t(k)}</NavLink>)}
          <NavLink to="/account" onClick={onClose} className={link}>{t('nav.account')}</NavLink>
          <div className="flex items-center justify-between px-1">
            <LanguageSwitch />
            <button type="button" onClick={() => { onClose(); void signOut() }} className="min-h-11 rounded-md px-3 text-sm font-semibold text-deep hover:bg-deep/5">{t('auth.logout')}</button>
          </div>
        </div>
      </div>
    </div>
  )
}
