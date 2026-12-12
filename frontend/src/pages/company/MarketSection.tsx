import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import Card from '../../components/ui/Card'
import Field from '../../components/ui/Field'
import Select from '../../components/ui/Select'
import { countriesByName, countryName } from '../../data/countries'

/** The company's one target market; '' = not chosen yet. Saves on change. */
export default function MarketSection() {
  const { t, i18n } = useTranslation()
  const [market, setMarket] = useState<string | null>(null) // null: loading
  const [msg, setMsg] = useState('')
  useEffect(() => {
    api<{ country_code: string | null }>('/api/market').then((r) => setMarket(r.country_code ?? '')).catch(() => setMsg(t('errors.network')))
  }, [t])
  const save = async (code: string) => {
    setMsg('')
    try {
      const r = await api<{ country_code: string | null }>('/api/market', { method: 'PUT', json: { country_code: code || null } })
      setMarket(r.country_code ?? ''); setMsg(t('company.saved'))
    } catch (x) { setMsg(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
  }
  const lang = i18n.language
  const options = countriesByName(lang)
  return (
    <Card className="max-w-2xl mx-auto mt-6 space-y-3">
      <h2 className="text-xl font-semibold">{t('market.gate.label')}</h2>
      {market !== null && (
        <Field label={t('market.gate.label')}>
          <Select value={market} onChange={(e) => void save(e.target.value)}>
            <option value="">{t('onboarding.marketLater')}</option>
            {options.map((c) => <option key={c} value={c}>{countryName(c, lang)}</option>)}
          </Select>
        </Field>
      )}
      <p className="text-sm text-slate-600">{t('onboarding.marketNote')}</p>
      {msg && <p role="status" className="font-semibold">{msg}</p>}
    </Card>
  )
}
