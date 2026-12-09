import { useTranslation } from 'react-i18next'
import { EXPORT_COUNTRIES, countryName } from '../../data/countries'

const REGIONS: [string, string[]][] = [
  ['europe', ['DE', 'FR', 'NL', 'PL']],
  ['americas', ['US', 'CA', 'MX', 'BR']],
  ['mideast', ['AE', 'SA', 'QA']],
  ['asia', ['JP', 'KR', 'IN']],
  ['africa', ['EG', 'MA', 'NG', 'ZA']],
  ['neighbours', ['AZ', 'GE', 'KZ']],
]
const chip = 'rounded-full px-3 py-1 text-sm'
const soon = 'border border-dashed border-field text-muted'

export default function MarketsBand() {
  const { t, i18n } = useTranslation()
  const later = t('landing.markets.soon')
  return (
    <section className="bg-[#F3EEE5]">
      <div className="max-w-5xl mx-auto px-4 py-12">
        <h2 className="font-serif text-2xl font-semibold text-deep">{t('landing.markets.title')}</h2>
        <p className="mt-2 text-muted">{t('landing.markets.sub', { n: EXPORT_COUNTRIES.length })}</p>
        <div className="mt-6 grid gap-8 md:grid-cols-2">
          <div>
            <h3 className="font-semibold text-ink">{t('landing.markets.langs')}</h3>
            <ul className="mt-3 flex flex-wrap gap-2">
              <li className={`${chip} bg-deep text-white`}>English ✓</li>
              <li className={`${chip} bg-deep text-white`}>Deutsch ✓</li>
              <li className={`${chip} ${soon}`}>Français · {later}</li>
              <li className={`${chip} ${soon}`}>Español · {later}</li>
              <li className={`${chip} ${soon}`}><span lang="ar" dir="rtl">العربية</span> · {later}</li>
              <li className={`${chip} ${soon}`}><span lang="ru">Русский</span> · {later}</li>
            </ul>
          </div>
          <div>
            <h3 className="font-semibold text-ink">{t('landing.markets.targets')}</h3>
            <dl className="mt-3 space-y-2 text-sm">
              {REGIONS.map(([r, codes]) => (
                <div key={r} className="flex gap-2">
                  <dt className="w-24 shrink-0 font-semibold text-deep">{t(`landing.markets.regions.${r}`)}</dt>
                  <dd className="text-ink">{codes.map((c) => countryName(c, i18n.language)).join(', ')}, …</dd>
                </div>
              ))}
            </dl>
          </div>
        </div>
      </div>
    </section>
  )
}
