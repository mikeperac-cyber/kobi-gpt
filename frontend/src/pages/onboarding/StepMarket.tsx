import { useTranslation } from 'react-i18next'
import Field from '../../components/ui/Field'
import Select from '../../components/ui/Select'
import { countriesByName, countryName } from '../../data/countries'

/** The target market, or "" = the producer picks it later. No country is pre-selected. */
export default function StepMarket({ value, onChange }: { value: string; onChange(v: string): void }) {
  const { t, i18n } = useTranslation()
  const lang = i18n.language
  const options = countriesByName(lang)
  return (
    <section aria-labelledby="step-h">
      <h2 id="step-h" className="text-xl font-semibold">{t('onboarding.marketTitle')}</h2>
      <p className="text-slate-600 mb-4">{t('onboarding.marketIntro')}</p>
      <Field label={t('market.gate.label')}>
        <Select value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">{t('onboarding.marketLater')}</option>
          {options.map((c) => <option key={c} value={c}>{countryName(c, lang)}</option>)}
        </Select>
      </Field>
      <p className="text-sm text-slate-600 mt-3">{t('onboarding.marketNote')}</p>
    </section>
  )
}
