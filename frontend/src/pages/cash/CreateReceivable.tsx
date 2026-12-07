import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../../api/client'
import Button from '../../components/ui/Button'
import Field from '../../components/ui/Field'
import Input from '../../components/ui/Input'
import Modal from '../../components/ui/Modal'
import { formatMoney } from '../../i18n/format'
import { errKey } from './types'

type Source = { deal: { leadId: string; value: number; currency: string } } | { quote: { id: string; total: number; currency: string; payment_terms: string } }

/** "Alacak oluştur" on a won deal or a sent quote: asks for the due date(s), then creates the receivable(s). */
export default function CreateReceivable(src: Source) {
  const { t } = useTranslation()
  const split = 'quote' in src && src.quote.payment_terms === 'advance_30_70'
  const [open, setOpen] = useState(false)
  const [done, setDone] = useState(false)
  const [dates, setDates] = useState(['', ''])
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const cur = 'deal' in src ? src.deal.currency : src.quote.currency
  const total = 'deal' in src ? src.deal.value : src.quote.total
  const advance = Math.round(total * 0.3 * 100) / 100
  const shares = split ? [[t('cash.from.advance'), advance], [t('cash.from.balance'), Math.round((total - advance) * 100) / 100]] as const : ([[t('cash.from.single'), total]] as const)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setErr(''); setBusy(true)
    const due = dates.slice(0, shares.length)
    try {
      if ('deal' in src) await api(`/api/cash/from-deal/${src.deal.leadId}`, { method: 'POST', json: { due_date: due[0] } })
      else await api(`/api/cash/from-quote/${src.quote.id}`, { method: 'POST', json: { due_dates: due } })
      setDone(true); setOpen(false)
    } catch (x) {
      if (x instanceof ApiError && x.code === 'already_created') { setDone(true); setOpen(false) } // created earlier: the link is the useful answer
      else setErr(t(errKey(x)))
    }
    setBusy(false)
  }

  if (done) return <Link to="/cash" className="min-h-11 inline-flex items-center underline font-semibold">{t('cash.from.created')} · {t('cash.from.view')} →</Link>
  return (
    <>
      <Button variant="secondary" onClick={() => setOpen(true)}>{t('cash.from.create')}</Button>
      {open && (
        <Modal title={t('deal' in src ? 'cash.from.dealTitle' : 'cash.from.quoteTitle')} onClose={() => setOpen(false)}>
          <form onSubmit={submit} className="space-y-3">
            <p className="text-sm text-slate-700">{t('cash.from.hint')}</p>
            {shares.map(([label, amount], i) => (
              <Field key={i} label={`${label}: ${formatMoney(amount, cur)} · ${t('cash.from.dueDate')}`}>
                <Input type="date" required value={dates[i]} onChange={(e) => setDates(dates.map((d, j) => (j === i ? e.target.value : d)))} />
              </Field>
            ))}
            {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
            <Button type="submit" disabled={busy}>{t('cash.from.save')}</Button>
          </form>
        </Modal>
      )}
    </>
  )
}
