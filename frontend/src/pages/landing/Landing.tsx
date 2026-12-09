import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import LandingTopBar from './LandingTopBar'
import SampleCarousel from './SampleCarousel'
import LandingSections from './LandingSections'
import '@fontsource/noto-sans/cyrillic-400.css'

const cta = 'min-h-11 px-5 inline-flex items-center justify-center rounded-lg font-semibold outline-white on-teal'

export default function Landing() {
  const { t, i18n } = useTranslation()
  useEffect(() => {
    const prev = document.title
    document.title = t('landing.title')
    return () => { document.title = prev }
  }, [t, i18n.language])
  const regions = t('landing.hero.regions', { returnObjects: true }) as string[]
  return (
    <div className="min-h-screen flex flex-col bg-cream">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded-md focus:bg-white focus:p-2 focus:text-deep">{t('nav.skip')}</a>
      <LandingTopBar />
      <main id="main" className="flex-1">
        <section className="bg-deep">
          <div className="max-w-5xl mx-auto px-4 py-12 md:py-16 grid gap-8 md:grid-cols-2 md:items-center">
            <div>
              <h1 className="font-serif text-3xl md:text-4xl font-semibold text-white">{t('landing.hero.title')}</h1>
              <p className="mt-4 text-[#CFE3E1]">{t('landing.hero.body')} <strong className="text-white">{t('landing.hero.bodyStrong')}</strong></p>
              <ul className="mt-4 flex flex-wrap gap-2">
                {regions.map((r) => <li key={r} className="rounded-full border border-white/30 px-3 py-1 text-sm text-[#CFE3E1]">{r}</li>)}
              </ul>
              <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-1">
                <Link to="/register" className={`${cta} bg-accent text-white hover:bg-accent-hover`}>{t('landing.hero.cta')}</Link>
                <a href="#helpers" className="min-h-11 inline-flex items-center text-white underline underline-offset-4 outline-white on-teal">{t('landing.hero.how')}</a>
              </div>
              <p className="mt-3 text-sm text-[#8FB3B0]">{t('landing.hero.small')}</p>
            </div>
            <SampleCarousel />
          </div>
        </section>
        <LandingSections />
        <section className="bg-deep">
          <div className="max-w-5xl mx-auto px-4 py-12 text-center">
            <h2 className="font-serif text-2xl md:text-3xl font-semibold text-white">{t('landing.final.title')}</h2>
            <p className="mt-3 text-[#CFE3E1]">{t('landing.final.body')}</p>
            <Link to="/register" className={`${cta} mt-6 bg-accent text-white hover:bg-accent-hover`}>{t('landing.hero.cta')}</Link>
          </div>
        </section>
      </main>
      <footer className="bg-deep">
        <div className="max-w-5xl mx-auto px-4 py-2 flex flex-wrap items-center justify-between gap-x-4 text-sm">
          <Link to="/privacy" className="min-h-11 inline-flex items-center text-[#CFE3E1] underline outline-white on-teal">{t('landing.footer.privacy')}</Link>
          <Link to="/terms" className="min-h-11 inline-flex items-center text-[#CFE3E1] underline outline-white on-teal">{t('landing.footer.terms')}</Link>
          <Link to="/login" className="min-h-11 inline-flex items-center text-[#CFE3E1] underline outline-white on-teal">{t('landing.nav.login')}</Link>
        </div>
      </footer>
    </div>
  )
}
