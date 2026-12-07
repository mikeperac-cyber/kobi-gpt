import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api/client'
import Button from '../../components/ui/Button'
import Field from '../../components/ui/Field'
import Input from '../../components/ui/Input'
import Modal from '../../components/ui/Modal'
import Select from '../../components/ui/Select'
import Skeleton from '../../components/ui/Skeleton'
import { formatDate, formatMoney, numToInput, parseLocaleNumber } from '../../i18n/format'
import { CATEGORIES, CURRENCIES, errKey, todayTr, type Recurring } from './types'

function CostForm({ initial, onDone }: { initial?: Recurring; onDone(): void }) {
  const { t } = useTranslation()
  const [f, setF] = useState({
    name: initial?.name ?? '', category: initial?.category ?? 'other', amount: numToInput(initial?.amount), currency: initial?.currency ?? 'TRY',
    cadence: initial?.cadence ?? 'monthly', day_of_month: String(initial?.day_of_month ?? 1), start_date: initial?.start_date ?? todayTr(), end_date: initial?.end_date ?? '',
  })
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })

  async function submit(e: FormEvent) {
    e.preventDefault()
    const amount = parseLocaleNumber(f.amount)
    if (!amount || amount <= 0) { setErr(t('cash.form.errAmount')); return }
    setErr(''); setBusy(true)
    const json = { ...f, name: f.name.trim(), amount, day_of_month: Number(f.day_of_month), end_date: f.end_date || null }
    try { await api(initial ? `/api/cash/recurring/${initial.id}` : '/api/cash/recurring', { method: initial ? 'PUT' : 'POST', json }); onDone() }
    catch (x) { setErr(t(errKey(x))); setBusy(false) }
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <Field label={t('cash.recurring.name')}><Input required maxLength={120} value={f.name} onChange={set('name')} /></Field>
      <div className="grid grid-cols-[1fr_auto] gap-2">
        <Field label={t('cash.form.amount')} hint={t('cash.form.amountHint')}><Input inputMode="decimal" value={f.amount} onChange={set('amount')} /></Field>
        <Field label={t('cash.form.currency')}><Select value={f.currency} onChange={set('currency')}>{CURRENCIES.map((c) => <option key={c}>{c}</option>)}</Select></Field>
      </div>
      <div className="grid gap-2 sm:grid-cols-2">
        <Field label={t('cash.recurring.category')}><Select value={f.category} onChange={set('category')}>{CATEGORIES.map((c) => <option key={c} value={c}>{t(`cash.category.${c}`)}</option>)}</Select></Field>
        <Field label={t('cash.recurring.cadence')}>
          <Select value={f.cadence} onChange={set('cadence')}>{(['monthly', 'quarterly', 'yearly'] as const).map((c) => <option key={c} value={c}>{t(`cash.recurring.cadences.${c}`)}</option>)}</Select>
        </Field>
        <Field label={t('cash.recurring.day')} hint={t('cash.recurring.dayHint')}><Input type="number" inputMode="numeric" min={1} max={31} required value={f.day_of_month} onChange={set('day_of_month')} /></Field>
        <span />
        <Field label={t('cash.recurring.start')}><Input type="date" required value={f.start_date} onChange={set('start_date')} /></Field>
        <Field label={t('cash.recurring.end')}><Input type="date" min={f.start_date} value={f.end_date} onChange={set('end_date')} /></Field>
      </div>
      {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
      <Button type="submit" disabled={busy}>{t('cash.form.save')}</Button>
    </form>
  )
}

/** Recurring costs (wages, rent, SGK, loan instalments). `adding` is driven by the page's "+ Ekle" button. */
export default function RecurringList({ rev, adding, onClose, onDone }: { rev: number; adding: boolean; onClose(): void; onDone(notice?: string): void }) {
  const { t } = useTranslation()
  const [rows, setRows] = useState<Recurring[] | null>(null)
  const [err, setErr] = useState('')
  const [edit, setEdit] = useState<Recurring | null>(null)

  useEffect(() => {
    let off = false
    api<Recurring[]>('/api/cash/recurring').then((r) => !off && setRows(r)).catch((x) => !off && setErr(errKey(x)))
    return () => { off = true }
  }, [rev])

  const saved = () => { setEdit(null); onClose(); onDone() }
  async function remove(c: Recurring) {
    try { await api(`/api/cash/recurring/${c.id}`, { method: 'DELETE' }); onDone() } catch (x) { onDone(t(errKey(x))) }
  }

  if (err) return <p role="alert" className="text-brand font-semibold">{t(err)}</p>
  if (!rows) return <div role="status"><span className="sr-only">{t('cash.list.loading')}</span><Skeleton className="h-24" /></div>
  return (
    <div className="space-y-3">
      {rows.length === 0 && <p className="text-slate-700">{t('cash.recurring.empty')}</p>}
      <ul className="space-y-2">
        {rows.map((c) => (
          <li key={c.id} className="border border-slate-200 rounded-md p-3 space-y-2">
            <p className="font-semibold">{c.name} · {formatMoney(c.amount, c.currency)}</p>
            <p className="text-sm text-slate-800">
              {t('cash.recurring.every', { cadence: t(`cash.recurring.cadences.${c.cadence}`), day: c.day_of_month })} · {t(`cash.category.${c.category}`)}
              {' · '}{t('cash.recurring.from', { start: formatDate(c.start_date) })}{c.end_date && ` · ${t('cash.recurring.until', { end: formatDate(c.end_date) })}`}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" onClick={() => setEdit(c)}>{t('cash.recurring.edit')}</Button>
              <Button variant="ghost" aria-label={t('cash.recurring.deleteAria', { name: c.name })} onClick={() => void remove(c)}>{t('cash.recurring.delete')}</Button>
            </div>
          </li>
        ))}
      </ul>
      {(adding || edit) && (
        <Modal title={t(edit ? 'cash.recurring.editTitle' : 'cash.recurring.addTitle')} onClose={() => { setEdit(null); onClose() }}>
          <CostForm initial={edit ?? undefined} onDone={saved} />
        </Modal>
      )}
    </div>
  )
}
