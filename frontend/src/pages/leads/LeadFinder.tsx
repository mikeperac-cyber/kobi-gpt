import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import AgentSteps from '../../components/AgentSteps'
import Flag from '../../components/Flag'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import Field from '../../components/ui/Field'
import Select from '../../components/ui/Select'
import { EXPORT_COUNTRIES, countryName } from '../../data/countries'
import { useJob } from '../../hooks/useJob'
import CsvImport from './CsvImport'

const BUYER_TYPES = ['importer', 'distributor', 'wholesaler', 'retailer'] as const
const STEPS = ['queries', 'search', 'read_sites', 'qualify']

interface Candidate {
  company_name: string; website: string; domain: string; source_url: string; country: string
  buyer_type: string | null; fit_reason: string; evidence: string; verified: boolean
  email: string | null; lead_id: string | null
}
interface FinderResult { candidates: Candidate[]; reason: 'search_unavailable' | 'no_results' | null }

export default function LeadFinder({ onDone, onCancel }: { onDone(): void; onCancel(): void }) {
  const { t, i18n } = useTranslation()
  const [products, setProducts] = useState<{ id: string; name_tr: string }[]>([])
  const [productId, setProductId] = useState('')
  const [country, setCountry] = useState('DE')
  const [buyerType, setBuyerType] = useState<string>('importer')
  const [jobId, setJobId] = useState<string | null>(null)
  const [picked, setPicked] = useState<number[]>([])
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [note, setNote] = useState('')
  const [handled, setHandled] = useState<number[]>([]) // accepted here; the polled job result is not refetched
  const [csv, setCsv] = useState(false)
  const { job, done } = useJob(jobId)

  useEffect(() => {
    api<{ id: string; name_tr: string }[]>('/api/products')
      .then((p) => { setProducts(p); setProductId((cur) => cur || p[0]?.id || '') })
      .catch(() => setErr(t('errors.network')))
    // the company's target market is the default country; DE stays when it cannot be read
    api<{ company: { country_code?: string } }>('/api/dashboard').then((d) => d.company.country_code && setCountry(d.company.country_code)).catch(() => undefined)
  }, [t])

  const fail = (x: unknown) => setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network'))
  const countries = EXPORT_COUNTRIES.includes(country) ? EXPORT_COUNTRIES : [country, ...EXPORT_COUNTRIES]

  async function start() {
    setErr(''); setNote(''); setBusy(true); setPicked([]); setHandled([])
    try {
      const r = await api<{ job_id: string }>('/api/leads/discover', { method: 'POST', json: { product_id: productId, country, country_name: countryName(country, 'en'), buyer_type: buyerType } })
      setJobId(r.job_id)
    } catch (x) { fail(x) }
    setBusy(false)
  }

  async function accept() {
    setErr(''); setNote(''); setBusy(true)
    try {
      const r = await api<{ skipped: unknown[] }>(`/api/leads/discover/${jobId}/accept`, { method: 'POST', json: { indexes: picked } })
      onDone()
      if (r.skipped.length > 0) { setHandled((h) => [...h, ...picked]); setPicked([]); setNote(t('leads.finder.skipped', { count: r.skipped.length })) } else onCancel()
    } catch (x) { fail(x) }
    setBusy(false)
  }

  if (csv) return <CsvImport onDone={onDone} onCancel={onCancel} />

  const result = done && job?.status === 'done' ? (job.result as unknown as FinderResult | null) : null
  const candidates = result?.candidates ?? []
  const toggle = (i: number) => setPicked((p) => (p.includes(i) ? p.filter((x) => x !== i) : p.length < 20 ? [...p, i] : p))

  return (
    <Card className="space-y-4">
      <h2 className="text-lg font-semibold">{t('leads.finder.title')}</h2>
      <p className="text-sm text-slate-700">{t('leads.finder.legalNote')}</p>

      {!jobId && (
        <form onSubmit={(e) => { e.preventDefault(); void start() }} className="space-y-3">
          <div className="grid sm:grid-cols-3 gap-3">
            <Field label={t('leads.finder.product')}>
              <Select value={productId} onChange={(e) => setProductId(e.target.value)} required>
                {products.map((p) => <option key={p.id} value={p.id}>{p.name_tr}</option>)}
              </Select>
            </Field>
            <Field label={t('leads.finder.country')}>
              <Select value={country} onChange={(e) => setCountry(e.target.value)}>
                {countries.map((c) => <option key={c} value={c}>{countryName(c, i18n.language)}</option>)}
              </Select>
            </Field>
            <Field label={t('leads.finder.buyerType')}>
              <Select value={buyerType} onChange={(e) => setBuyerType(e.target.value)}>
                {BUYER_TYPES.map((b) => <option key={b} value={b}>{t(`leads.finder.types.${b}`)}</option>)}
              </Select>
            </Field>
          </div>
          {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
          <div className="flex gap-2">
            <Button type="submit" disabled={busy || !productId}>{t('leads.finder.start')}</Button>
            <Button type="button" variant="secondary" onClick={onCancel}>{t('common.cancel')}</Button>
          </div>
        </form>
      )}

      {jobId && !done && (
        <AgentSteps steps={job?.steps ?? STEPS.map((key) => ({ key, status: 'waiting' as const, elapsed_ms: null }))}
          labels={(k) => t(`leads.finder.steps.${k}.label`)} explain={(k) => t(`leads.finder.steps.${k}.explain`)} />
      )}

      {done && job?.status === 'error' && (
        <div role="status" className="rounded-md bg-slate-100 p-4 space-y-3">
          <p>{t('agent.failed')}</p>
          <Button onClick={() => setJobId(null)}>{t('agent.retry')}</Button>
        </div>
      )}

      {result && (
        <div className="space-y-3">
          {result.reason && (
            <div role="status" className="rounded-md bg-slate-100 p-4 space-y-3">
              <p>{t(result.reason === 'search_unavailable' ? 'leads.finder.unavailable' : 'leads.finder.noResults')}</p>
              <div className="flex gap-2">
                {result.reason === 'search_unavailable' && <Button onClick={() => setCsv(true)}>{t('leads.importCsv')}</Button>}
                <Button variant="secondary" onClick={() => setJobId(null)}>{t('leads.finder.again')}</Button>
              </div>
            </div>
          )}
          {candidates.length > 0 && <p className="text-sm text-slate-700">{t('leads.finder.pick', { n: candidates.length })}</p>}
          <ul className="space-y-3">
            {candidates.map((c, i) => {
              const added = !!c.lead_id || handled.includes(i) // lead_id may be "pending" while another accept is in flight
              return (
                <li key={i} className="border border-slate-200 rounded-md p-3 space-y-2">
                  <label className="flex gap-3 items-start min-h-11 cursor-pointer">
                    <input type="checkbox" className="mt-1 w-5 h-5 shrink-0" checked={added || picked.includes(i)} disabled={added} onChange={() => toggle(i)} />
                    <span className="min-w-0 space-y-1">
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold">{c.company_name}</span>
                        <Flag country={c.country} />
                        {c.buyer_type && <Badge>{t(`leads.finder.types.${c.buyer_type}`, { defaultValue: c.buyer_type })}</Badge>}
                        {added && <Badge>{t('leads.finder.added')}</Badge>}
                      </span>
                      <span className="block text-sm">{c.fit_reason}</span>
                    </span>
                  </label>
                  <div className="pl-8 space-y-1 text-sm">
                    <a href={c.website} target="_blank" rel="noopener noreferrer" className="underline break-all">{c.domain}</a>
                    {c.evidence && <blockquote className="border-l-4 border-slate-300 pl-3 text-slate-700">“{c.evidence}”</blockquote>}
                    <p>{c.email || t('leads.finder.noEmail')}</p>
                    {!c.verified && <p className="font-semibold text-amber-800">{t('leads.finder.unverified')}</p>}
                  </div>
                </li>
              )
            })}
          </ul>
          {note && <p role="status" className="text-sm font-semibold text-slate-800">{note}</p>}
          {err &&<p role="alert" className="text-brand font-semibold">{err}</p>}
          <div className="flex flex-wrap gap-2">
            {candidates.length > 0 && <Button disabled={busy || picked.length === 0} onClick={() => void accept()}>{t('leads.finder.accept')}</Button>}
            {candidates.length > 0 && <Button variant="secondary" onClick={() => setJobId(null)}>{t('leads.finder.again')}</Button>}
            <Button variant="secondary" onClick={onCancel}>{t('common.cancel')}</Button>
          </div>
        </div>
      )}
    </Card>
  )
}
