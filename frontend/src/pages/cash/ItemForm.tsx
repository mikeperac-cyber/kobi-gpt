import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import PasteDraft from '../../components/PasteDraft'
import Button from '../../components/ui/Button'
import Field from '../../components/ui/Field'
import Input from '../../components/ui/Input'
import Select from '../../components/ui/Select'
import { formatDate, formatMoney, numToInput, parseLocaleNumber } from '../../i18n/format'
import { CATEGORIES, CURRENCIES, errKey, todayTr, type Item, type Kind } from './types'

/** Shared submit: a 409 (record changed elsewhere) closes the form with the message and reloads the page. */
function useSubmit(onDone: (notice?: string) => void) {
  const { t } = useTranslation()
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  async function run(fn: () => Promise<unknown>) {
    setErr(''); setBusy(true)
    try { await fn(); onDone() }
    catch (x) {
      if (x instanceof ApiError && x.status === 409) onDone(t(x.messageKey))
      else { setErr(t(errKey(x))); setBusy(false) }
    }
  }
  return { err, busy, setErr, run }
}

export function ItemForm({ initial, kind, onDone }: { initial?: Item; kind: Kind; onDone(notice?: string): void }) {
  const { t } = useTranslation()
  const [f, setF] = useState({
    kind: initial?.kind ?? kind, counterparty: initial?.counterparty ?? '', amount: numToInput(initial?.amount), currency: initial?.currency ?? 'TRY',
    due_date: initial?.due_date ?? '', issue_date: initial?.issue_date ?? '', invoice_no: initial?.invoice_no ?? '',
    description: initial?.description ?? '', category: initial?.category ?? '',
  })
  const [bad, setBad] = useState<{ amount?: boolean; name?: boolean }>({})
  const { err, busy, run } = useSubmit(onDone)
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })

  function submit(e: FormEvent) {
    e.preventDefault()
    const amount = parseLocaleNumber(f.amount)
    const b = { amount: !amount || amount <= 0, name: !f.counterparty.trim() }
    setBad(b)
    if (b.amount || b.name) return
    const json = {
      kind: f.kind, counterparty: f.counterparty.trim(), amount, currency: f.currency, due_date: f.due_date,
      issue_date: f.issue_date || null, invoice_no: f.invoice_no.trim() || null, description: f.description.trim(),
      category: f.kind === 'payable' && f.category ? f.category : null,
    }
    void run(() => api(initial ? `/api/cash/items/${initial.id}` : '/api/cash/items', { method: initial ? 'PUT' : 'POST', json }))
  }

  type Guess = { kind: Kind | null; counterparty: string | null; amount: number | null; currency: string | null; due_date: string | null
    issue_date: string | null; invoice_no: string | null; description: string | null; category: string | null }
  // the guess fills empty fields only; kind and currency have defaults, so the guess wins there
  const applyGuess = (g: Guess) => setF((x) => ({
    ...x, kind: g.kind ?? x.kind, currency: g.currency ?? x.currency, counterparty: x.counterparty || (g.counterparty ?? ''),
    amount: x.amount || numToInput(g.amount ?? undefined), due_date: x.due_date || (g.due_date ?? ''),
    issue_date: x.issue_date || (g.issue_date ?? ''), invoice_no: x.invoice_no || (g.invoice_no ?? ''),
    description: x.description || (g.description ?? ''), category: x.category || (g.category ?? ''),
  }))

  return (
    <form onSubmit={submit} className="space-y-3">
      {!initial && <PasteDraft<Guess> form="money_item" hint={t('pasteDraft.moneyHint')} onDraft={applyGuess} />}
      <Field label={t('cash.form.kind')}>
        <Select value={f.kind} onChange={set('kind')}>{(['receivable', 'payable'] as const).map((k) => <option key={k} value={k}>{t(`cash.kind.${k}`)}</option>)}</Select>
      </Field>
      <Field label={t('cash.form.counterparty')} error={bad.name ? t('cash.form.errRequired') : undefined}>
        <Input value={f.counterparty} maxLength={200} onChange={set('counterparty')} />
      </Field>
      <div className="grid grid-cols-[1fr_auto] gap-2">
        <Field label={t('cash.form.amount')} hint={t('cash.form.amountHint')} error={bad.amount ? t('cash.form.errAmount') : undefined}>
          <Input inputMode="decimal" value={f.amount} onChange={set('amount')} />
        </Field>
        <Field label={t('cash.form.currency')}>
          <Select value={f.currency} onChange={set('currency')}>{CURRENCIES.map((c) => <option key={c}>{c}</option>)}</Select>
        </Field>
      </div>
      <div className="grid gap-2 sm:grid-cols-2">
        <Field label={t('cash.form.dueDate')}><Input type="date" required value={f.due_date} onChange={set('due_date')} /></Field>
        <Field label={t('cash.form.issueDate')}><Input type="date" value={f.issue_date} onChange={set('issue_date')} /></Field>
        <Field label={t('cash.form.invoiceNo')}><Input value={f.invoice_no} maxLength={60} onChange={set('invoice_no')} /></Field>
        {f.kind === 'payable' && (
          <Field label={t('cash.form.category')}>
            <Select value={f.category} onChange={set('category')}>
              <option value="">{t('cash.category.none')}</option>
              {CATEGORIES.map((c) => <option key={c} value={c}>{t(`cash.category.${c}`)}</option>)}
            </Select>
          </Field>
        )}
      </div>
      <Field label={t('cash.form.description')}><Input value={f.description} maxLength={500} onChange={set('description')} /></Field>
      {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
      <Button type="submit" disabled={busy}>{t('cash.form.save')}</Button>
    </form>
  )
}

export function PaymentForm({ item, onDone }: { item: Item; onDone(notice?: string): void }) {
  const { t } = useTranslation()
  const [date, setDate] = useState(todayTr())
  const [amount, setAmount] = useState(numToInput(item.remaining))
  const { err, busy, setErr, run } = useSubmit(onDone)
  const money = (n: number) => formatMoney(n, item.currency)

  function submit(e: FormEvent) {
    e.preventDefault()
    const n = parseLocaleNumber(amount)
    if (!n || n <= 0) { setErr(t('cash.form.errAmount')); return }
    void run(() => api(`/api/cash/items/${item.id}/payments`, { method: 'POST', json: { date, amount: n } }))
  }

  return (
    <div className="space-y-4">
      <p className="font-semibold">{item.counterparty} · {t('cash.pay.remaining', { amount: money(item.remaining) })}</p>
      <form onSubmit={submit} className="space-y-3">
        <div className="grid grid-cols-2 gap-2">
          <Field label={t('cash.pay.date')}><Input type="date" required max={todayTr()} value={date} onChange={(e) => setDate(e.target.value)} /></Field>
          <Field label={t('cash.pay.amount')}><Input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
        </div>
        {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
        <Button type="submit" disabled={busy || item.remaining <= 0}>{t('cash.pay.save')}</Button>
      </form>
      <div>
        <h3 className="font-semibold text-sm mb-1">{t('cash.pay.history')}</h3>
        {item.payments.length === 0 ? <p className="text-sm text-slate-700">{t('cash.pay.none')}</p> : (
          <ul className="space-y-1">
            {item.payments.map((p, n) => (
              <li key={n} className="flex items-center justify-between gap-2 text-sm">
                <span>{formatDate(p.date)} · {money(p.amount)}</span>
                <Button variant="ghost" disabled={busy} aria-label={t('cash.pay.removeAria', { date: formatDate(p.date) })}
                  onClick={() => void run(() => api(`/api/cash/items/${item.id}/payments/${n}`, { method: 'DELETE' }))}>{t('cash.pay.remove')}</Button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
