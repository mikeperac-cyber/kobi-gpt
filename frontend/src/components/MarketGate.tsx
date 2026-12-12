import { useEffect, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../api/client'
import { EXPORT_COUNTRIES, countryName } from '../data/countries'
import Button from './ui/Button'
import Card from './ui/Card'
import Field from './ui/Field'
import Select from './ui/Select'

/** Shows children(market) once the company has a target market; until then asks for one and hides the feature. */
export default function MarketGate({ children, onCancel }: { children(market: string): ReactNode; onCancel?(): void }) {
  const { t, i18n } = useTranslation()
  const [market, setMarket] = useState<string | null | undefined>(undefined) // undefined: still loading
  const [pick, setPick] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => {
    api<{ country_code: string | null }>('/api/market').then((r) => setMarket(r.country_code)).catch(() => setErr(t('errors.network')))
  }, [t])

  async function save() {
    setErr(''); setBusy(true)
    try {
      setMarket((await api<{ country_code: string }>('/api/market', { method: 'PUT', json: { country_code: pick } })).country_code)
    } catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
    setBusy(false)
  }

  if (market) return <>{children(market)}</>
  if (market === undefined) return err ? <p role="alert" className="text-brand font-semibold">{err}</p> : <p className="text-slate-600">{t('common.loading')}</p>
  const lang = i18n.language
  const options = [...EXPORT_COUNTRIES].sort((a, b) => countryName(a, lang).localeCompare(countryName(b, lang), lang))
  return (
    <Card className="space-y-4">
      <h2 className="text-lg font-semibold">{t('market.gate.title')}</h2>
      <p className="text-sm text-slate-700">{t('market.gate.body')}</p>
      <form onSubmit={(e) => { e.preventDefault(); void save() }} className="space-y-3 max-w-sm">
        <Field label={t('market.gate.label')}>
          <Select value={pick} onChange={(e) => setPick(e.target.value)} required>
            <option value="" disabled>{t('market.gate.placeholder')}</option>
            {options.map((c) => <option key={c} value={c}>{countryName(c, lang)}</option>)}
          </Select>
        </Field>
        {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
        <div className="flex gap-2">
          <Button type="submit" disabled={!pick || busy}>{t('market.gate.save')}</Button>
          {onCancel && <Button type="button" variant="ghost" onClick={onCancel}>{t('common.cancel')}</Button>}
        </div>
      </form>
    </Card>
  )
}
