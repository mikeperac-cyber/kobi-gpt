import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../../api/client'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import { PageSkeleton } from '../../components/ui/Skeleton'
import { formatDate, formatNumber } from '../../i18n/format'

type Offer = { credits: number; eur: number }
export interface Billing {
  plan: string; period: string; plan_credits: number; extra_credits: number; balance: number; unlimited: boolean
  prices: Record<string, number>; plans: Record<string, Offer>; pack: Offer
  history: { delta: number; kind: string; action: string | null; note: string; created_at: string }[]
  open_request: { want: string; created_at: string } | null
}

const WANTS = ['start', 'pro', 'pack'] as const

export default function BillingPage() {
  const { t } = useTranslation()
  const [b, setB] = useState<Billing | null>(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState('')
  const msg = useCallback((x: unknown) => (x instanceof ApiError ? t(x.messageKey) : t('errors.network')), [t])
  const load = useCallback(() => api<Billing>('/api/billing').then(setB).catch((x) => setErr(msg(x))), [msg])
  useEffect(() => { void load() }, [load])
  if (!b) return <PageSkeleton error={err} />

  const ask = async (want: (typeof WANTS)[number]) => {
    setBusy(want); setErr('')
    try { await api('/api/billing/request', { method: 'POST', json: { want } }); await load() } catch (x) { setErr(msg(x)) }
    setBusy('')
  }
  const offer = (w: (typeof WANTS)[number]) => (w === 'pack' ? b.pack : b.plans[w])

  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">{t('billing.title')}</h1>
      <Card>
        {b.unlimited ? <p className="text-lg font-semibold">{t('billing.unlimited')}</p> : (
          <>
            <p className="text-sm text-muted">{t('billing.balance')}</p>
            <p className="font-serif text-4xl font-semibold text-deep" data-testid="balance">{formatNumber(b.balance)}</p>
            <p className="text-sm mt-1">{t('billing.split', { plan: formatNumber(b.plan_credits), extra: formatNumber(b.extra_credits) })}</p>
          </>
        )}
        <p className="mt-2"><Badge>{t(`billing.plans.${b.plan}`)}</Badge></p>
        <p className="text-sm text-muted mt-2">{t('billing.how')}</p>
      </Card>

      {!b.unlimited && (
        <Card>
          <h2 className="text-lg font-semibold">{t('billing.getMore')}</h2>
          <p className="text-sm text-muted mb-3">{t('billing.getMoreIntro')}{' '}
            <Link to="/terms#iade" className="underline">{t('legal.refundLink')}</Link></p>
          {b.open_request && <p role="status" className="mb-3 rounded-lg border border-line bg-cream px-3 py-2 text-sm">
            {t('billing.requested', { what: t(`billing.wants.${b.open_request.want}`) })}</p>}
          <ul className="grid gap-3 sm:grid-cols-3">
            {WANTS.map((w) => (
              <li key={w} className="rounded-lg border border-line p-3 flex flex-col gap-1">
                <p className="font-semibold">{t(`billing.wants.${w}`)}</p>
                <p className="text-sm">{t(w === 'pack' ? 'billing.packCredits' : 'billing.monthlyCredits', { n: formatNumber(offer(w).credits) })}</p>
                <p className="text-sm text-muted">{t(w === 'pack' ? 'billing.oneOff' : 'billing.perMonth', { eur: formatNumber(offer(w).eur) })}</p>
                <Button type="button" variant="secondary" className="mt-auto" disabled={!!b.open_request || !!busy} onClick={() => void ask(w)}>
                  {busy === w ? t('billing.sending') : t('billing.ask')}
                </Button>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {err && <p role="alert" className="text-brand font-semibold">{err}</p>}

      <Card>
        <h2 className="text-lg font-semibold mb-2">{t('billing.prices')}</h2>
        <table className="w-full text-left text-sm">
          <tbody>
            {Object.entries(b.prices).filter(([, n]) => n > 0).map(([k, n]) => (
              <tr key={k} className="border-t border-line"><th scope="row" className="py-1 font-normal">{t(`billing.actions.${k}`)}</th>
                <td className="py-1 text-right">{t('billing.credits', { count: n })}</td></tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card>
        <h2 className="text-lg font-semibold mb-2">{t('billing.history')}</h2>
        {b.history.length === 0 ? <p className="text-sm text-muted">{t('billing.noHistory')}</p> : (
          <table className="w-full text-left text-sm">
            <tbody>
              {b.history.map((h, i) => (
                <tr key={i} className="border-t border-line">
                  <td className="py-1 text-muted whitespace-nowrap">{formatDate(h.created_at)}</td>
                  <td className="py-1">{h.action ? t(`billing.actions.${h.action}`) : t(`billing.kinds.${h.kind}`)}{h.note && h.kind === 'grant' ? ` · ${h.note}` : ''}</td>
                  <td className={`py-1 text-right font-semibold ${h.delta < 0 ? '' : 'text-success'}`}>{h.delta > 0 ? `+${h.delta}` : h.delta}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </section>
  )
}
