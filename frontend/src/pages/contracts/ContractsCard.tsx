import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import { api, ApiError } from '../../api/client'
import AgentSteps from '../../components/AgentSteps'
import Button from '../../components/ui/Button'
import Field from '../../components/ui/Field'
import Select from '../../components/ui/Select'
import Textarea from '../../components/ui/Textarea'
import { useJob } from '../../hooks/useJob'
import { formatDate, formatMoney } from '../../i18n/format'
import type { Quote } from '../quotes/types'
import type { Contract } from './types'

type Row = Pick<Contract, 'id' | 'kind' | 'status' | 'created_at'>
const STEPS = ['fields', 'terms', 'checks']

/** The lead's contracts and the two "prepare" buttons. Opening a prepared contract goes to the editor. */
export default function ContractsCard({ lead, quotes }: { lead: string; quotes: Quote[] }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [rows, setRows] = useState<Row[]>([])
  const [kind, setKind] = useState<Contract['kind'] | null>(null)
  const [quote, setQuote] = useState('')
  const [notes, setNotes] = useState('')
  const [jobId, setJobId] = useState<string | null>(null)
  const [err, setErr] = useState('')
  const { job, done } = useJob(jobId)

  useEffect(() => { api<Row[]>(`/api/contracts?lead_id=${lead}`).then(setRows).catch(() => undefined) }, [lead])
  const made = done && job?.status === 'done' ? (job.result as { contract?: Contract } | null)?.contract : undefined
  useEffect(() => { if (made) navigate(`/contracts/${made.id}`) }, [made, navigate])

  const open = (k: Contract['kind']) => { setKind(k); setQuote(quotes[0]?.id ?? ''); setNotes(''); setErr('') }
  async function prepare() {
    setErr('')
    try {
      const body = { kind, lead_id: lead, notes, ...(kind === 'sales_contract' ? { quote_id: quote } : {}) }
      setJobId((await api<{ job_id: string }>('/api/contracts', { method: 'POST', json: body })).job_id)
    } catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
  }
  const running = !!jobId && !done

  return (
    <section aria-labelledby="contracts-card" className="rounded-lg border border-line bg-white p-4 space-y-3">
      <h2 id="contracts-card" className="text-lg font-semibold">{t('contracts.title')}</h2>
      <p className="text-sm text-slate-700">{t('contracts.intro')}</p>
      {rows.length === 0 ? <p className="text-sm">{t('contracts.none')}</p> : (
        <ul className="space-y-1">
          {rows.map((r) => (
            <li key={r.id}>
              <Link to={`/contracts/${r.id}`} className="underline min-h-11 inline-flex items-center">
                {t(`contracts.kinds.${r.kind}`)} · {t(`contracts.status.${r.status}`)} · {formatDate(r.created_at)}
              </Link>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="secondary" onClick={() => open('nda')}>{t('contracts.prepareNda')}</Button>
        <Button type="button" variant="secondary" disabled={quotes.length === 0} onClick={() => open('sales_contract')}>{t('contracts.prepareSales')}</Button>
      </div>
      {quotes.length === 0 && <p className="text-sm text-slate-700">{t('contracts.noQuote')}</p>}

      {kind && !running && (
        <div className="rounded-md border border-slate-200 p-3 space-y-3">
          <h3 className="font-semibold">{t(`contracts.kinds.${kind}`)}</h3>
          {kind === 'sales_contract' && (
            <Field label={t('contracts.quote')}>
              <Select value={quote} onChange={(e) => setQuote(e.target.value)}>
                {quotes.map((q) => <option key={q.id} value={q.id}>{formatDate(q.created_at)} · {formatMoney(q.total, q.currency)}</option>)}
              </Select>
            </Field>
          )}
          <Field label={t('contracts.notes')} hint={t('contracts.notesHint')}>
            <Textarea value={notes} maxLength={2000} rows={3} onChange={(e) => setNotes(e.target.value)} />
          </Field>
          <p className="text-sm text-slate-700">{t('contracts.notesCost')}</p>
          <div className="flex gap-2">
            <Button type="button" onClick={() => void prepare()}>{t('contracts.prepare')}</Button>
            <Button type="button" variant="secondary" onClick={() => setKind(null)}>{t('contracts.cancel')}</Button>
          </div>
        </div>
      )}
      {running && (
        <AgentSteps steps={job?.steps ?? STEPS.map((key) => ({ key, status: 'waiting' as const, elapsed_ms: null }))}
          labels={(k) => t(`contracts.steps.${k}.label`)} explain={(k) => t(`contracts.steps.${k}.explain`)} />
      )}
      {done && job?.status === 'error' && <p role="status" className="rounded-md bg-slate-100 p-3">{t('agent.failed')}</p>}
      {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
    </section>
  )
}
