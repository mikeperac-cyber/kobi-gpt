import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import Input from '../../components/ui/Input'
import Modal from '../../components/ui/Modal'
import Skeleton from '../../components/ui/Skeleton'
import { formatDate, formatMoney } from '../../i18n/format'
import { ItemForm, PaymentForm } from './ItemForm'
import { errKey, todayTr, type Item, type Kind } from './types'

/** Open receivables or payables (rows load on their own so a failure stays inside the tab). `rev` bumps after any change. */
export default function ItemList({ kind, rev, onDone }: { kind: Kind; rev: number; onDone(notice?: string): void }) {
  const { t } = useTranslation()
  const [rows, setRows] = useState<Item[] | null>(null)
  const [err, setErr] = useState('')
  const [closed, setClosed] = useState(false)
  const [q, setQ] = useState('')
  const [modal, setModal] = useState<{ pay?: Item; edit?: Item } | null>(null)

  useEffect(() => {
    let off = false
    api<Item[]>(`/api/cash/items?kind=${kind}&include_closed=${closed ? 1 : 0}`)
      .then((r) => { if (!off) { setRows(r); setErr('') } })
      .catch((x) => !off && setErr(errKey(x)))
    return () => { off = true }
  }, [kind, closed, rev])

  const done = (notice?: string) => { setModal(null); onDone(notice) }
  async function toggleCancel(it: Item) {
    try { await api(`/api/cash/items/${it.id}`, { method: 'PATCH', json: { cancelled: !it.cancelled } }); onDone() }
    catch (x) { onDone(t(x instanceof ApiError ? x.messageKey : 'errors.network')) }
  }

  if (err) return <p role="alert" className="text-brand font-semibold">{t(err)}</p>
  if (!rows) return <div role="status"><span className="sr-only">{t('cash.list.loading')}</span><Skeleton className="h-24" /></div>
  const needle = q.trim().toLocaleLowerCase('tr')
  const shown = rows.filter((r) => !needle || r.counterparty.toLocaleLowerCase('tr').includes(needle))
  const today = todayTr()

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex-1 min-w-48"><Input type="search" aria-label={t('cash.list.search')} placeholder={t('cash.list.search')} value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <label className="min-h-11 inline-flex items-center gap-2 text-sm">
          <input type="checkbox" className="size-5" checked={closed} onChange={(e) => setClosed(e.target.checked)} />{t('cash.list.showClosed')}
        </label>
      </div>
      {shown.length === 0 && <p className="text-slate-700">{t(kind === 'receivable' ? 'cash.list.emptyReceivable' : 'cash.list.emptyPayable')}</p>}
      <ul className="space-y-2">
        {shown.map((it) => {
          const overdue = it.status === 'open' || it.status === 'partly_paid' ? it.due_date < today : false
          return (
            <li key={it.id} className="border border-slate-200 rounded-md p-3 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold">{it.counterparty}</span>
                <Badge>{t(`cash.status.${it.status}`)}</Badge>
                {overdue && <Badge className="bg-red-100 text-red-900">{t('cash.status.overdue')}</Badge>}
              </div>
              <p className="text-sm text-slate-800">
                {t('cash.list.due')}: {formatDate(it.due_date)} · {t('cash.list.remaining')}: <span className="font-semibold">{formatMoney(it.remaining, it.currency)}</span>
                {it.remaining !== it.amount && <span className="text-slate-600"> ({t('cash.list.of', { amount: formatMoney(it.amount, it.currency) })})</span>}
                {it.invoice_no && <span className="text-slate-600"> · {t('cash.list.invoice')}: {it.invoice_no}</span>}
              </p>
              <div className="flex flex-wrap gap-2">
                {!it.cancelled && it.status !== 'paid' && <Button variant="secondary" onClick={() => setModal({ pay: it })}>{t('cash.list.pay')}</Button>}
                {it.payments.length > 0 && it.status === 'paid' && <Button variant="secondary" onClick={() => setModal({ pay: it })}>{t('cash.pay.history')}</Button>}
                <Button variant="secondary" onClick={() => setModal({ edit: it })}>{t('cash.list.edit')}</Button>
                <Button variant="ghost" onClick={() => void toggleCancel(it)}>{t(it.cancelled ? 'cash.list.reopen' : 'cash.list.cancel')}</Button>
              </div>
            </li>
          )
        })}
      </ul>
      {modal?.pay && <Modal title={t('cash.pay.title')} onClose={() => setModal(null)}><PaymentForm item={modal.pay} onDone={done} /></Modal>}
      {modal?.edit && <Modal title={t('cash.form.editTitle')} onClose={() => setModal(null)}><ItemForm initial={modal.edit} kind={kind} onDone={done} /></Modal>}
    </div>
  )
}
