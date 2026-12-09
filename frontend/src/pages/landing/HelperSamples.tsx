import { useTranslation } from 'react-i18next'
import { countryName } from '../../data/countries'

const card = 'rounded-xl bg-white p-4 text-ink shadow-lg border border-line'
const label = 'text-xs font-semibold tracking-wide text-muted'

export function StorefrontSample() {
  const { t, i18n } = useTranslation()
  return (
    <div className={card}>
      <p className={label}>{t('landing.carousel.label', { country: countryName('JP', i18n.language) })}</p>
      <p lang="en" className="mt-2 font-serif text-lg font-semibold">Extra Virgin Olive Oil from Ayvalık</p>
      <div className="mt-3 h-24 rounded-lg" style={{ background: 'linear-gradient(135deg,#C9D49A,#7A8B3C)' }} />
      <div className="mt-3 h-2 w-4/5 rounded bg-line" />
      <div className="mt-2 h-2 w-3/5 rounded bg-line" />
    </div>
  )
}

export function GtipSample() {
  const { t } = useTranslation()
  return (
    <div className={card}>
      <p className={label}>{t('landing.helpers.gtip.label')}</p>
      <p className="mt-2 font-serif text-lg font-semibold">{t('landing.helpers.gtip.code')}</p>
      <p className="mt-2 text-sm">{t('landing.helpers.gtip.reason')}</p>
      <div className="mt-3 h-2 w-4/5 rounded bg-line" />
      <span className="mt-4 inline-block rounded-md border border-field px-3 py-1.5 text-sm font-semibold text-deep">{t('landing.helpers.gtip.confirm')}</span>
    </div>
  )
}

export function BuyersSample() {
  const { t, i18n } = useTranslation()
  return (
    <div className={card}>
      <p className={label}>{t('landing.helpers.buyers.label', { country: countryName('AE', i18n.language) })}</p>
      <p lang="en" className="mt-2 font-serif text-lg font-semibold">Dear Mr. Al Mansoori, …</p>
      <p className="mt-2 text-sm text-muted">TR: Sayın Al Mansoori, …</p>
      <div className="mt-3 h-2 w-4/5 rounded bg-line" />
      <span className="mt-4 inline-block rounded-md bg-accent px-3 py-1.5 text-sm font-semibold text-white">{t('landing.helpers.buyers.pill')}</span>
    </div>
  )
}
