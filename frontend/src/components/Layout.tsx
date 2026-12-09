import { useEffect, useRef, useState } from 'react'
import { Link, Outlet, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../auth/AuthContext'
import RfqToast from './RfqToast'
import BottomBar from './frame/BottomBar'
import MenuSheet from './frame/MenuSheet'
import SideNav from './frame/SideNav'
import TopBar from './frame/TopBar'
import { useMenuCounts } from './frame/useMenuCounts'
import { useRfqAlerts } from '../hooks/useRfqAlerts'

export default function Layout() {
  const { t } = useTranslation()
  const { user, loading } = useAuth()
  const { pathname } = useLocation()
  // the sheet is open for one page of one session: a link outside it (the toast) or a sign-out closes it by changing the key
  const [sheetKey, setSheetKey] = useState<string | null>(null)
  const opener = useRef<HTMLElement | null>(null)
  const full = !!user?.has_company // sign-in and setup screens get the bare frame: top bar only
  const sheet = sheetKey === `${pathname}|${full}`
  const setSheet = (open: boolean) => setSheetKey(open ? `${pathname}|${full}` : null)
  const openSheet = () => { opener.current = document.activeElement as HTMLElement | null; setSheet(true) }
  const main = useRef<HTMLElement>(null)
  const first = useRef(true)
  const { alerts, dismiss } = useRfqAlerts(full)
  const { companyName, ...counts } = useMenuCounts(full, alerts.length)
  // keyboard users: a route change must not leave focus on a removed element
  useEffect(() => { if (first.current) { first.current = false; return } main.current?.focus() }, [pathname])
  // the sheet is phone-only (md:hidden): widening the screen must not leave an invisible modal with an inert page
  useEffect(() => {
    const mq = window.matchMedia('(min-width: 768px)')
    const close = () => { if (mq.matches) setSheetKey(null) }
    mq.addEventListener('change', close)
    return () => mq.removeEventListener('change', close)
  }, [])
  const modal = full && sheet
  return (
    <>
    {/* inert: nothing behind the open menu sheet can take focus or clicks */}
    <div inert={modal} className="min-h-screen flex flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded-md focus:bg-white focus:p-2 focus:text-deep">{t('nav.skip')}</a>
      {full && <SideNav counts={counts} companyName={companyName} />}
      {/* no top bar until the session answers: bare vs full is unknown, and the page shows its own loading state meanwhile */}
      {!loading && <TopBar bare={!full} onOpenMenu={openSheet} />}
      <div className={`flex-1 flex flex-col ${full ? 'pb-[calc(3.75rem+env(safe-area-inset-bottom))] md:pb-0 md:pl-60' : ''}`}>
        <main id="main" ref={main} tabIndex={-1} className="outline-none flex-1 w-full max-w-5xl mx-auto px-4 py-6"><Outlet /></main>
        <footer className="text-center text-sm text-slate-600 py-4">
          <Link to="/privacy" className="underline inline-flex min-h-11 items-center">{t('nav.privacy')}</Link>
        </footer>
      </div>
      {full && <BottomBar counts={counts} onMore={openSheet} sheetOpen={sheet} />}
    </div>
    <MenuSheet open={modal} opener={opener} onClose={() => setSheet(false)} counts={counts} />
    <RfqToast alerts={alerts} onClose={dismiss} />
    </>
  )
}
