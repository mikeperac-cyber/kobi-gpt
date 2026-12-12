import { useCallback, useEffect, useRef, useState } from 'react'
import { PageSkeleton } from '../../components/ui/Skeleton'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import Modal from '../../components/ui/Modal'
import DemoBadge from '../../components/DemoBadge'
import { formatDate, formatMoney, parseLocaleNumber } from '../../i18n/format'
import Field from '../../components/ui/Field'
import Input from '../../components/ui/Input'
import Select from '../../components/ui/Select'
import FollowupCard from './FollowupCard'
import LeadPhone from './LeadPhone'
import OutreachDraft from './OutreachDraft'
import ReplyAssistant from './ReplyAssistant'
import SampleTask from './SampleTask'
import ScoreBreakdown from './ScoreBreakdown'
import CreateReceivable from '../cash/CreateReceivable'
import type { Lead, Message } from './types'
import { OUTGOING } from './types'
import type { Quote } from '../quotes/types'
import ContractsCard from '../contracts/ContractsCard'
import { countsChanged } from '../../components/frame/useMenuCounts'

export default function LeadDetail() {
  const { t } = useTranslation()
  const { id = '' } = useParams()
  const [lead, setLead] = useState<Lead | null>(null)
  const [msgs, setMsgs] = useState<Message[]>([])
  const [sent, setSent] = useState<Quote[]>([])
  const [draft, setDraft] = useState<Message | null>(null)
  const [deal, setDeal] = useState({ amount: '', currency: 'EUR' })
  const [confirm, setConfirm] = useState<'won' | 'lost' | 'do_not_contact' | null>(null)
  const [busy, setBusy] = useState(false)
  const [sample, setSample] = useState(false)
  const [products, setProducts] = useState<{ id: string; name_tr: string }[]>([])
  const [pitchProduct, setPitchProduct] = useState('')
  const [pitching, setPitching] = useState(false)
  const [params] = useSearchParams()
  const [err, setErr] = useState('')
  const draftRef = useRef<HTMLDivElement>(null)
  const opened = useRef(false)

  const load = useCallback(async () => {
    try {
      const [l, m, q] = await Promise.all([api<Lead>(`/api/leads/${id}`), api<Message[]>(`/api/leads/${id}/messages`), api<Quote[]>('/api/quotes')])
      setLead(l); setMsgs(m); setSent(q.filter((x) => x.lead_id === id && OUTGOING.includes(x.status)))
    } catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
  }, [id, t])
  useEffect(() => { void load() }, [load])
  useEffect(() => { api<{ id: string; name_tr: string }[]>('/api/products').then((p) => { setProducts(p); setPitchProduct((c) => c || p[0]?.id || '') }).catch(() => undefined) }, [])
  useEffect(() => { // ?draft=<id> comes from the approval queue's Edit button
    const want = params.get('draft')
    const m = want ? msgs.find((x) => x.id === want && x.status === 'draft') : undefined
    if (m && !opened.current) { opened.current = true; setDraft(m) }
  }, [msgs, params])
  useEffect(() => { if (draft) draftRef.current?.scrollIntoView({ block: 'nearest' }) }, [draft?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  async function prepare() {
    setBusy(true); setErr('')
    try { setDraft(await api<Message>(`/api/leads/${id}/draft`, { method: 'POST', json: { tone: [] } })); countsChanged(); await load() }
    catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
    setBusy(false)
  }

  async function pitch() {
    setPitching(true); setErr('')
    try {
      const r = await api<{ pitch_pdf_url: string; fallback: boolean }>(`/api/leads/${id}/pitch`, { method: 'POST', json: { product_id: pitchProduct } })
      setLead((l) => l && { ...l, pitch_pdf_url: r.pitch_pdf_url, pitch_product_id: pitchProduct, pitch_fallback: r.fallback })
    } catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
    setPitching(false)
  }

  const dealValue = parseLocaleNumber(deal.amount)
  async function setStatus(s: string) {
    setConfirm(null); setErr('')
    const extra = s === 'won' ? { deal_value: dealValue, deal_currency: deal.currency } : {}
    try { await api(`/api/leads/${id}`, { method: 'PATCH', json: { status: s, ...extra } }); await load() }
    catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
  }

  async function confirmSent(kind: 'messages' | 'quotes', docId: string) {
    setErr('')
    try { await api(`/api/${kind}/${docId}/confirm-sent`, { method: 'POST' }); await load() }
    catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
  }

  async function setLoyal(loyal: boolean) {
    setErr('')
    try { setLead(await api<Lead>(`/api/leads/${id}/loyal`, { method: 'PATCH', json: { loyal } })) }
    catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
  }

  if (!lead) return <PageSkeleton error={err} />
  const blocked = lead.status === 'do_not_contact'
  const closed = blocked || lead.status === 'won' || lead.status === 'lost'

  return (
    <section className="space-y-4">
      <Link to="/leads" className="underline min-h-11 inline-flex items-center">← {t('leads.detail.back')}</Link>
      <Card className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-semibold">{lead.company_name}</h1>
          {lead.is_demo && <DemoBadge />}
        </div>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="font-semibold">{t('leads.colCountry')}</dt><dd>{lead.country}</dd>
          <dt className="font-semibold">{t('leads.detail.contact')}</dt><dd>{[lead.contact_name, lead.email].filter(Boolean).join(' · ') || '—'}
            {lead.email && lead.email_bounced === lead.email && <p className="font-semibold text-brand">{t('leads.detail.emailBounced')}</p>}</dd>
          <dt className="font-semibold">{t('leads.detail.phone')}</dt><dd><LeadPhone lead={lead} onSaved={setLead} /></dd>
          {lead.website && <><dt className="font-semibold">{t('leads.detail.website')}</dt><dd>{lead.website}</dd></>}
          <dt className="font-semibold">{t('leads.colStatus')}</dt><dd>{t(`leads.status.${lead.status}`)}</dd>
          {lead.deal_value != null && lead.deal_currency && <><dt className="font-semibold">{t('leads.detail.dealValue')}</dt>
            <dd>{formatMoney(lead.deal_value, lead.deal_currency)} <span className="text-slate-600">{t('leads.detail.selfReported')}</span></dd></>}
          <dt className="font-semibold">{t('leads.colScore')}</dt><dd><ScoreBreakdown score={lead.score} breakdown={lead.score_breakdown} /></dd>
          <dt className="font-semibold">{t('leads.detail.sourceNote')}</dt><dd>{lead.source_note}</dd>
          <dt className="font-semibold">{t('leads.colCreated')}</dt><dd>{formatDate(lead.created_at)}</dd>
          {lead.products_of_interest && lead.products_of_interest.length > 0 && <><dt className="font-semibold">{t('leads.detail.products')}</dt><dd>{lead.products_of_interest.join(', ')}</dd></>}
          {lead.quantity ? <><dt className="font-semibold">{t('leads.detail.quantity')}</dt><dd>{String(lead.quantity)}</dd></> : null}
        </dl>
        {lead.notes && (
          <div>
            <h2 className="font-semibold text-sm">{lead.source === 'rfq' ? t('leads.detail.rfqMessage') : t('leads.detail.notes')}</h2>
            <p className="whitespace-pre-wrap bg-slate-50 rounded-md p-3">{lead.notes}</p>
          </div>
        )}
        {lead.source === 'web_search' && lead.source_url && (
          <div className="rounded-md bg-slate-50 p-3 space-y-1 text-sm">
            <h2 className="font-semibold">{t('leads.detail.whereFound')}</h2>
            <a href={lead.source_url} target="_blank" rel="noopener noreferrer" className="underline break-all">{lead.source_url}</a>
            {lead.evidence && <blockquote className="border-l-4 border-slate-300 pl-3 text-slate-700">“{lead.evidence}”</blockquote>}
            {lead.verified === false && <p className="font-semibold text-amber-800">{t('leads.finder.unverified')}</p>}
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          <Button onClick={prepare} disabled={busy || blocked} aria-describedby={blocked ? 'dnc-note' : undefined}>{busy ? t('leads.detail.preparing') : t('leads.detail.prepare')}</Button>
          {!blocked && <Link to={`/leads/${id}/quote`} className="min-h-11 inline-flex items-center px-4 rounded-md font-semibold border border-slate-300 bg-white">{t('leads.detail.prepareQuote')}</Link>}
          {!blocked && <Button variant="secondary" onClick={() => setSample(true)}>{t('leads.detail.sample')}</Button>}
          {!closed && <Button variant="secondary" onClick={() => setConfirm('won')}>{t('leads.detail.markWon')}</Button>}
          {!closed && <Button variant="secondary" onClick={() => setConfirm('lost')}>{t('leads.detail.markLost')}</Button>}
          {!blocked && <Button variant="secondary" onClick={() => setConfirm('do_not_contact')}>{t('leads.detail.markDnc')}</Button>}
        </div>
        {!blocked && products.length > 0 && (
          <div className="flex flex-wrap items-end gap-2">
            {products.length > 1 && (
              <label className="text-sm font-semibold">{t('leads.pitch.product')}
                <Select value={pitchProduct} onChange={(e) => setPitchProduct(e.target.value)} className="mt-1 font-normal">
                  {products.map((p) => <option key={p.id} value={p.id}>{p.name_tr}</option>)}
                </Select>
              </label>
            )}
            <Button variant="secondary" onClick={() => void pitch()} disabled={pitching || !pitchProduct}>{pitching ? t('leads.pitch.preparing') : t('leads.pitch.prepare')}</Button>
            {lead.pitch_pdf_url && <a href={lead.pitch_pdf_url} target="_blank" rel="noopener noreferrer" className="min-h-11 inline-flex items-center px-4 rounded-md font-semibold border border-slate-300 bg-white">{t('leads.pitch.download')}</a>}
          </div>
        )}
        {lead.pitch_pdf_url && lead.pitch_fallback && <p className="text-sm text-slate-700">{t('leads.pitch.fallback')}</p>}
        {lead.status === 'won' && (
          <label className="min-h-11 flex items-center gap-3 font-semibold">
            <input type="checkbox" className="size-5" checked={!!lead.loyal} onChange={(e) => void setLoyal(e.target.checked)} />
            <span>{t('leads.loyal')}<span className="block text-sm font-normal text-slate-700">{t('leads.loyalHint')}</span></span>
          </label>
        )}
        {lead.status === 'won' && lead.deal_value != null && lead.deal_currency && (
          <div><CreateReceivable deal={{ leadId: id, value: lead.deal_value, currency: lead.deal_currency }} /></div>
        )}
        {blocked && <p id="dnc-note" className="text-sm text-slate-700">{t('leads.detail.blocked')}</p>}
        {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
      </Card>

      {lead.followup_due && !blocked && !draft && (
        <FollowupCard lead={id} due={lead.followup_due} onDraft={(m) => { setDraft(m); countsChanged(); void load() }} />
      )}

      <div ref={draftRef}>
        {draft && <OutreachDraft lead={id} message={draft} onChange={(m) => { setDraft(m); void load() }} onReplace={(m) => { setDraft(m); void load() }} onClose={(e) => { setDraft(null); void load().then(() => e && setErr(e)) }} />}
      </div>

      {sample && <SampleTask lead={id} onClose={() => setSample(false)} />}

      <ReplyAssistant lead={id} blocked={blocked} onResult={load} onEditDraft={setDraft} />

      {sent.length > 0 && (
        <Card className="space-y-3">
          <h2 className="text-lg font-semibold">{t('quotes.docs.title')}</h2>
          <p className="text-sm text-slate-700">{t('quotes.docs.hint')}</p>
          <ul className="space-y-2">
            {sent.map((q) => (
              <li key={q.id} className="border border-slate-200 rounded-md p-3 space-y-2">
                <p className="text-sm font-semibold">{t('quotes.docs.quote', { date: formatDate(q.created_at), total: formatMoney(q.total, q.currency) })}</p>
                <p className="text-sm">{t(`leads.detail.msgStatus.${q.status}`, { defaultValue: q.status })}</p>
                <SentConfirm doc={q} onConfirm={() => confirmSent('quotes', q.id)} />
                <div className="flex flex-wrap gap-2">
                  {(['proforma', 'packing'] as const).map((k) => (
                    <a key={k} href={`/api/quotes/${q.id}/documents/${k}`} className="min-h-11 inline-flex items-center px-4 rounded-md font-semibold border border-slate-300 bg-white">{t(`quotes.docs.${k}`)}</a>
                  ))}
                  <CreateReceivable quote={q} />
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {id && <ContractsCard lead={id} quotes={sent} />}

      <Card className="space-y-3">
        <h2 className="text-lg font-semibold">{t('leads.detail.history')}</h2>
        {msgs.length === 0 && <p className="text-slate-700">{t('leads.detail.noHistory')}</p>}
        <ul className="space-y-2">
          {msgs.map((m) => (
            <li key={m.id} className="border border-slate-200 rounded-md p-3 space-y-1">
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <span className="font-semibold">{m.direction === 'inbound' ? t('leads.detail.inbound') : t('leads.detail.outbound')}</span>
                <span>{t(`leads.detail.msgStatus.${m.status}`, { defaultValue: m.status })}</span>
                <span className="text-slate-600">{formatDate(m.created_at)}</span>
              </div>
              {m.subject && <p className="font-semibold">{m.subject}</p>}
              <p className="whitespace-pre-wrap text-sm line-clamp-4">{m.body}</p>
              {m.status === 'draft' && m.direction === 'outbound' && <Button variant="secondary" onClick={() => setDraft(m)}>{t('leads.detail.openDraft')}</Button>}
              <SentConfirm doc={m} onConfirm={() => confirmSent('messages', m.id)} />
            </li>
          ))}
        </ul>
      </Card>

      {confirm && (
        <Modal title={t('leads.detail.confirmTitle')} onClose={() => setConfirm(null)}>
          <p>{t('leads.detail.confirmBody', { status: t(`leads.status.${confirm}`) })}</p>
          {confirm === 'do_not_contact' && <p className="font-semibold mt-2">{t('leads.detail.dncWarn')}</p>}
          {confirm === 'won' && (
            <div className="mt-3 space-y-2">
              <p className="text-sm text-slate-700">{t('leads.detail.dealHint')}</p>
              <div className="flex gap-2 items-end">
                <div className="flex-1"><Field label={t('leads.detail.dealValue')}>
                  <Input inputMode="decimal" value={deal.amount} onChange={(e) => setDeal({ ...deal, amount: e.target.value })} />
                </Field></div>
                <Field label={t('leads.detail.dealCurrency')}>
                  <Select value={deal.currency} onChange={(e) => setDeal({ ...deal, currency: e.target.value })}>
                    {['EUR', 'USD', 'TRY'].map((c) => <option key={c} value={c}>{c}</option>)}
                  </Select>
                </Field>
              </div>
            </div>
          )}
          <div className="flex gap-2 mt-4">
            <Button disabled={confirm === 'won' && !(dealValue && dealValue > 0)} onClick={() => setStatus(confirm)}>{t('leads.detail.confirm')}</Button>
            <Button variant="secondary" onClick={() => setConfirm(null)}>{t('common.cancel')}</Button>
          </div>
        </Modal>
      )}
    </section>
  )
}

/** A hand-off to the mail app or WhatsApp: only the producer knows whether they pressed send. */
function SentConfirm({ doc, onConfirm }: { doc: { status: string; producer_confirmed_at?: string | null }; onConfirm: () => void }) {
  const { t } = useTranslation()
  if (doc.status !== 'handed_off') return null
  if (doc.producer_confirmed_at) return <p className="text-sm text-slate-700">{t('leads.detail.youConfirmed')}</p>
  return <Button variant="secondary" onClick={onConfirm}>{t('leads.detail.confirmSent')}</Button>
}
