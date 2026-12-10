import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../../api/client'
import AgentSteps from '../../components/AgentSteps'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import { formatDate, formatMoney, formatNumber } from '../../i18n/format'
import { useJob } from '../../hooks/useJob'
import { monthName } from './types'

type Finding = { code: string; severity: 'high' | 'medium' | 'info'; numbers: Record<string, number | string | null>; link: string }
type Review = { id: string; findings: Finding[]; advice: { items: { code: string; text: string }[]; ask_accountant: string[] }; source: string; created_at: string }
type Result = { review: Review | null; empty?: boolean; has_data?: boolean }

const STEPS = ['findings', 'advice']
const SEVERITY_STYLE = { high: 'bg-red-100 text-red-800', medium: 'bg-amber-100 text-amber-900', info: '' }
const LINKS: Record<string, string> = { '/cash': 'cash', '/leads': 'leads', '/products': 'products' }

/** The computed numbers under each advice text: these never go through the AI. */
function Numbers({ n }: { n: Finding['numbers'] }) {
  const { t } = useTranslation()
  const shown = Object.entries(n).flatMap(([k, v]) => {
    if (v == null) return []
    if (k === 'month') return [`${t('finance.numbers.month')}: ${monthName(String(v))}`]
    if (k === 'counterparty') return [`${t('finance.numbers.counterparty')}: ${v}`]
    if (k.endsWith('_pct')) return [`${t(`finance.numbers.${k}`)}: ${t('finance.pct', { n: formatNumber(Number(v)) })}`]
    if (k.endsWith('_try')) return [`${t(`finance.numbers.${k}`)}: ${formatMoney(Number(v), 'TRY')} (${t('cash.estimated')})`]
    if (k.startsWith('amount_')) return [`${t('finance.numbers.amount_cur')}: ${formatMoney(Number(v), k.slice(7))}`]
    return [`${t(`finance.numbers.${k}`)}: ${formatNumber(Number(v))}`]
  })
  return shown.length ? <p className="text-sm text-slate-700">{shown.join(' · ')}</p> : null
}

export default function FinanceAdvisor() {
  const { t } = useTranslation()
  const [saved, setSaved] = useState<Review | null>(null)
  const [stale, setStale] = useState(false)
  const [jobId, setJobId] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const { job, done } = useJob(jobId)

  useEffect(() => { api<{ review: Review | null; stale: boolean }>('/api/finance/advice').then((d) => { setSaved(d.review); setStale(!!d.review && d.stale) }).catch(() => undefined) }, [])

  async function review() {
    setErr(''); setBusy(true)
    try { setJobId((await api<{ job_id: string }>('/api/finance/advice', { method: 'POST' })).job_id) }
    catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
    setBusy(false)
  }

  const running = (!!jobId && !done) || (busy && !jobId)
  const failed = done && job?.status === 'error'
  const result = done && job?.status === 'done' ? (job.result as unknown as Result | null) : null
  const empty = !!result?.empty
  const shown = result ? result.review : saved
  const text = (code: string) => shown?.advice.items.find((i) => i.code === code)?.text ?? ''

  return (
    <section aria-labelledby="finance-advisor" className="rounded-lg border border-line bg-white p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="finance-advisor" className="text-lg font-semibold">{t('finance.title')}</h2>
        <Button type="button" variant="secondary" disabled={running} onClick={() => void review()}>{t('finance.review')}</Button>
      </div>
      <p className="text-sm text-slate-700">{t('finance.intro')}</p>
      {running && (
        <AgentSteps steps={job?.steps ?? STEPS.map((key) => ({ key, status: 'waiting' as const, elapsed_ms: null }))}
          labels={(k) => t(`finance.steps.${k}.label`)} explain={(k) => t(`finance.steps.${k}.explain`)} />
      )}
      {failed && <p role="status" className="rounded-md bg-slate-100 p-3">{t('agent.failed')}</p>}
      {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
      {empty && <p role="status" className="rounded-md bg-slate-100 p-3">{t(result?.has_data ? 'finance.allClear' : 'finance.empty')}</p>}

      {shown && !running && (
        <>
          <p className="text-xs text-slate-600">{t('finance.from', { date: formatDate(shown.created_at) })}{!result && stale && <> · {t('finance.stale')}</>}</p>
          {shown.source === 'template' && <p role="status" className="text-sm">{t('finance.template')}</p>}
          <ul className="space-y-3">
            {shown.findings.map((f) => (
              <li key={f.code} className="rounded-md border border-slate-200 p-3 space-y-1">
                <Badge className={SEVERITY_STYLE[f.severity]}>{t(`finance.severity.${f.severity}`)}</Badge>
                <p>{text(f.code)}</p>
                <Numbers n={f.numbers} />
                {LINKS[f.link] && <Link to={f.link} className="inline-flex min-h-11 items-center underline font-semibold">{t(`finance.links.${LINKS[f.link]}`)}</Link>}
              </li>
            ))}
          </ul>
          {shown.advice.ask_accountant.length > 0 && (
            <div>
              <h3 className="font-semibold">{t('finance.askAccountant')}</h3>
              <ul className="list-disc pl-5">{shown.advice.ask_accountant.map((q) => <li key={q}>{q}</li>)}</ul>
            </div>
          )}
        </>
      )}
      <p className="text-xs text-slate-600 border-t border-slate-200 pt-2">{t('finance.footer')}</p>
    </section>
  )
}
