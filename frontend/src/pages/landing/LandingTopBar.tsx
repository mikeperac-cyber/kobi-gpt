import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import LanguageSwitch from '../../components/LanguageSwitch'
import { Logo } from '../../components/frame/TopBar'
import { onTeal } from '../../components/frame/shared'

export default function LandingTopBar() {
  const { t } = useTranslation()
  return (
    <header className="bg-deep">
      <div className="max-w-5xl mx-auto px-4 py-1 flex flex-wrap items-center justify-between gap-x-2">
        <Logo />
        <div className="flex flex-wrap items-center gap-x-1">
          <LanguageSwitch onDark />
          <Link to="/login" className={onTeal}>{t('landing.nav.login')}</Link>
          <Link to="/register" className="min-h-11 px-3 inline-flex items-center rounded-lg text-sm font-semibold bg-accent text-white hover:bg-accent-hover outline-white on-teal">{t('landing.nav.start')}</Link>
        </div>
      </div>
    </header>
  )
}
