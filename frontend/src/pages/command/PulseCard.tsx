import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../../api/client'
import AgentSteps from '../../components/AgentSteps'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import { formatDate, formatMoney, formatNumber } from '../../i18n/format'
import { fmtAmounts, monthName, type Amounts } from '../cash/types'
import { useJob } from '../../hooks/useJob'

export interface Pulse {
  week: string
  metrics: Record<string, number>
  narrative: { headline: string; highlights: { metric: string; text: string }[]; actions: { text: string; link: string }[] }
  source: 'llm' | 'template'
  ui_language?: string
  created_at: string
}
/** Plain forecast arithmetic from the cash plan; it never goes through the AI. */
export interface PulseCash { next_month_net: Amounts; next_month_net_try: number | null; overdue_receivables: Amounts; short_cash_month: string | null; has_snapshot: boolean }
export interface PulseData { pulse: Pulse | null; stale: boolean; cash: PulseCash | null }

const STEPS = ['metrics', 'narrative']
const TILES = ['pending_approvals', 'new_leads_7d', 'rfqs_7d', 'messages_sent_7d', 'quotes_open', 'won_7d', 'products_missing_cost', 'products_low_margin']

export default function PulseCard({ data }: { data: PulseData }) {
  const { t, i18n } = useTranslation()
  const [jobId, setJobId] = useState<string | null>(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const auto = useRef(false) // StrictMode mounts twice; one auto-refresh only
  const { job, done } = useJob(jobId)

  async function refresh() {
    setErr(''); setBusy(true)
    try { setJobId((await api<{ job_id: string }>('/api/business/pulse', { method: 'POST' })).job_id) }
    catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
    setBusy(false)
  }
  useEffect(() => {
    if (!data.stale || auto.current) return
    auto.current = true
    void refresh()
    // eslint-disable-next-line react-hooks/exhaustive-deps -- first load only
  }, [])

  const running = (!!jobId && !done) || (busy && !jobId) // busy && !jobId: the POST is in flight
  const failed = done && job?.status === 'error'
  const fresh = done && job?.status === 'done' ? (job.result as unknown as { pulse: Pulse } | null)?.pulse : null
  const pulse = fresh ?? data.pulse
  const n = pulse?.narrative

  return (
    <div className="space-y-4">
      {running && (
        <AgentSteps steps={job?.steps ?? STEPS.map((key) => ({ key, status: 'waiting' as const, elapsed_ms: null }))}
          labels={(k) => t(`command.pulse.steps.${k}.label`)} explain={(k) => t(`command.pulse.steps.${k}.explain`)} />
      )}
      {failed && <p role="status" className="rounded-md bg-slate-100 p-4">{t('agent.failed')}</p>}
      {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
      {!running && !pulse && !failed && !err && <p className="text-slate-700">{t('command.pulse.empty')}</p>}

      {pulse && (
        <>
          <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {TILES.map((k) => (
              <div key={k} className="flex flex-col-reverse rounded-md bg-slate-50 border border-slate-200 p-3">
                <dt className="text-sm text-slate-700">{t(`command.pulse.metrics.${k}`)}</dt>
                <dd className="text-2xl font-bold">{formatNumber(pulse.metrics[k] ?? 0)}</dd>
              </div>
            ))}
          </dl>
          <div className="space-y-2">
            <p className="flex flex-wrap items-center gap-2 text-sm text-slate-700">
              <Badge>{t(pulse.source === 'llm' ? 'command.pulse.aiSummary' : 'command.pulse.autoSummary')}</Badge>
              {t('command.pulse.updated', { date: formatDate(pulse.created_at) })}
            </p>
            {pulse.ui_language && pulse.ui_language !== (i18n.language === 'en' ? 'en' : 'tr') && <p className="text-sm text-slate-600" role="note">{t('command.pulse.langNote')}</p>}
            {n?.headline && <p className="font-semibold">{n.headline}</p>}
            {!!n?.highlights.length && <ul className="list-disc pl-5 space-y-1">{n.highlights.map((h, i) => <li key={i}>{h.text}</li>)}</ul>}
            {!!n?.actions.length && (
              <ul className="flex flex-wrap gap-2">
                {n.actions.map((a, i) => (
                  <li key={i}><Link to={a.link} className="inline-flex min-h-11 items-center underline font-semibold">{a.text} →</Link></li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
      {data.cash && (
        <div className="rounded-md border border-slate-200 p-3 space-y-1">
          <h3 className="font-semibold">{t('cash.pulse.title')}</h3>
          <dl className="text-sm space-y-1">
            <div className="flex flex-wrap justify-between gap-x-3"><dt>{t('cash.pulse.nextNet')}</dt>
              <dd className="font-semibold">{fmtAmounts(data.cash.next_month_net)}{data.cash.next_month_net_try != null && Object.keys(data.cash.next_month_net).some((c) => c !== 'TRY') && ` (${t('cash.approx', { amount: formatMoney(data.cash.next_month_net_try, 'TRY') })})`}</dd></div>
            <div className="flex flex-wrap justify-between gap-x-3"><dt>{t('cash.pulse.overdue')}</dt><dd className="font-semibold">{fmtAmounts(data.cash.overdue_receivables)}</dd></div>
            <div className="flex flex-wrap justify-between gap-x-3"><dt>{t('cash.pulse.short')}</dt>
              {data.cash.has_snapshot
                ? <dd className="font-semibold">{data.cash.short_cash_month ? monthName(data.cash.short_cash_month) : t('cash.pulse.none')}</dd>
                : <dd><Link to="/cash" className="underline font-semibold">{t('cash.pulse.noSnapshot')}</Link></dd>}</div>
          </dl>
          <Link to="/cash" className="inline-flex min-h-11 items-center underline font-semibold">{t('cash.pulse.open')} →</Link>
        </div>
      )}
      <Button variant="secondary" disabled={busy || running} onClick={() => void refresh()}>{t('command.pulse.refresh')}</Button>
    </div>
  )
}
