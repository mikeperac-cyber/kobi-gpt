import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import Field from '../../components/ui/Field'
import Input from '../../components/ui/Input'
import Select from '../../components/ui/Select'
import { PageSkeleton } from '../../components/ui/Skeleton'
import { formatDate, formatNumber, parseLocaleNumber } from '../../i18n/format'

const PLANS = ['trial', 'start', 'pro', 'house'] as const
type Row = { id: string; name: string; plan: string; plan_credits: number; extra_credits: number; used_this_month: number; plan_eur: number; paid_eur: number }
type Req = { id: string; company_id: string; company_name: string; email: string; want: string; note: string; created_at: string }
type Overview = { companies: Row[]; requests: Req[]; config: { prices: Record<string, number>; plans: Record<string, { credits: number; eur: number }> } }

function Grant({ row, onDone }: { row: Row; onDone(): void }) {
  const { t } = useTranslation()
  const [credits, setCredits] = useState('')
  const [note, setNote] = useState('')
  const [eur, setEur] = useState('')
  const [err, setErr] = useState('')
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const n = parseLocaleNumber(credits), paid = eur.trim() ? parseLocaleNumber(eur) : null
    if (!n || n <= 0 || !Number.isInteger(n) || !note.trim()) return setErr(t('errors.validation_error'))
    try {
      await api(`/api/admin/billing/${row.id}/grant`, { method: 'POST', json: { credits: n, note: note.trim(), eur: paid } })
      setCredits(''); setNote(''); setEur(''); setErr(''); onDone()
    } catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
  }
  return (
    <form onSubmit={submit} className="grid gap-2 sm:grid-cols-[6rem_1fr_6rem_auto] items-end">
      <Field label={t('adminBilling.credits')}><Input inputMode="numeric" value={credits} onChange={(e) => setCredits(e.target.value)} /></Field>
      <Field label={t('adminBilling.note')}><Input value={note} maxLength={200} placeholder={t('adminBilling.notePlaceholder')} onChange={(e) => setNote(e.target.value)} /></Field>
      <Field label={t('adminBilling.paid')}><Input inputMode="decimal" value={eur} onChange={(e) => setEur(e.target.value)} /></Field>
      <Button type="submit" variant="secondary">{t('adminBilling.grant')}</Button>
      {err && <p role="alert" className="text-brand text-sm sm:col-span-4">{err}</p>}
    </form>
  )
}

export default function AdminBilling() {
  const { t } = useTranslation()
  const [o, setO] = useState<Overview | null>(null)
  const [prices, setPrices] = useState<Record<string, string>>({})
  const [err, setErr] = useState('')
  const [saved, setSaved] = useState(false)
  const msg = useCallback((x: unknown) => (x instanceof ApiError ? t(x.messageKey) : t('errors.network')), [t])
  const load = useCallback(() => api<Overview>('/api/admin/billing').then((r) => {
    setO(r); setPrices(Object.fromEntries(Object.entries(r.config.prices).map(([k, v]) => [k, String(v)])))
  }).catch((x) => setErr(msg(x))), [msg])
  useEffect(() => { void load() }, [load])
  if (!o) return <PageSkeleton error={err} />

  const setPlan = async (id: string, plan: string) => {
    try { await api(`/api/admin/billing/${id}/plan`, { method: 'PUT', json: { plan } }); await load() } catch (x) { setErr(msg(x)) }
  }
  const close = async (id: string) => {
    try { await api(`/api/admin/billing/requests/${id}/close`, { method: 'POST' }); await load() } catch (x) { setErr(msg(x)) }
  }
  const savePrices = async () => {
    setSaved(false)
    const json = { prices: Object.fromEntries(Object.entries(prices).map(([k, v]) => [k, parseLocaleNumber(v) ?? 0])), plans: o.config.plans }
    try { await api('/api/admin/billing/config', { method: 'PUT', json }); setSaved(true); await load() } catch (x) { setErr(msg(x)) }
  }

  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">{t('adminBilling.title')}</h1>
      <p className="text-sm text-muted">{t('adminBilling.intro')}</p>
      {err && <p role="alert" className="text-brand font-semibold">{err}</p>}

      <Card>
        <h2 className="text-lg font-semibold mb-2">{t('adminBilling.requests')}</h2>
        {o.requests.length === 0 ? <p className="text-sm text-muted">{t('adminBilling.noRequests')}</p> : (
          <ul className="space-y-2">
            {o.requests.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center gap-2 border-t border-line pt-2 text-sm">
                <span className="font-semibold">{r.company_name}</span>
                <span>{t(`billing.wants.${r.want}`)}</span>
                <a className="underline" href={`mailto:${r.email}`}>{r.email}</a>
                <span className="text-muted">{formatDate(r.created_at)}</span>
                {r.note && <span className="text-muted">“{r.note}”</span>}
                <Button type="button" variant="secondary" className="ml-auto" onClick={() => void close(r.id)}>{t('adminBilling.close')}</Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {o.companies.map((c) => (
        <Card key={c.id}>
          <div className="flex flex-wrap items-center gap-3 mb-2">
            <h2 className="text-lg font-semibold flex-1">{c.name}</h2>
            <label className="text-sm flex items-center gap-2">{t('adminBilling.plan')}
              <Select value={c.plan} onChange={(e) => void setPlan(c.id, e.target.value)}>
                {PLANS.map((p) => <option key={p} value={p}>{t(`billing.plans.${p}`)}</option>)}
              </Select>
            </label>
          </div>
          <p className="text-sm mb-2">{t('adminBilling.row', { plan: formatNumber(c.plan_credits), extra: formatNumber(c.extra_credits),
            used: formatNumber(c.used_this_month), listEur: formatNumber(c.plan_eur), paidEur: formatNumber(c.paid_eur) })}</p>
          <Grant row={c} onDone={() => void load()} />
        </Card>
      ))}

      <Card>
        <h2 className="text-lg font-semibold mb-2">{t('adminBilling.prices')}</h2>
        <div className="grid gap-2 sm:grid-cols-2">
          {Object.keys(prices).map((k) => (
            <Field key={k} label={t(`billing.actions.${k}`)}>
              <Input inputMode="numeric" value={prices[k]} onChange={(e) => { setPrices({ ...prices, [k]: e.target.value }); setSaved(false) }} />
            </Field>
          ))}
        </div>
        <Button type="button" className="mt-3" onClick={() => void savePrices()}>{t('adminBilling.savePrices')}</Button>
        {saved && <p role="status" className="text-sm mt-2">{t('adminBilling.saved')}</p>}
      </Card>
    </section>
  )
}
