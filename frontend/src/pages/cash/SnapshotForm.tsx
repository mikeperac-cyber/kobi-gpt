import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api/client'
import Button from '../../components/ui/Button'
import Field from '../../components/ui/Field'
import Input from '../../components/ui/Input'
import { numToInput, parseLocaleNumber } from '../../i18n/format'
import { CURRENCIES, errKey, todayTr, type Amounts } from './types'

/** Cash on hand per currency + as-of date. Empty currency = left out. */
export default function SnapshotForm({ initial, onDone }: { initial: { as_of: string; amounts: Amounts } | null; onDone(notice?: string): void }) {
  const { t } = useTranslation()
  const [vals, setVals] = useState<Record<string, string>>(() => Object.fromEntries(CURRENCIES.map((c) => [c, numToInput(initial?.amounts[c])])))
  const [asOf, setAsOf] = useState(initial?.as_of ?? todayTr())
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  async function save(e: FormEvent) {
    e.preventDefault()
    const amounts: Amounts = {}
    for (const c of CURRENCIES) {
      if (!vals[c].trim()) continue
      const n = parseLocaleNumber(vals[c])
      if (n === null) { setErr(t('cash.snapshot.errAmount')); return }
      amounts[c] = n
    }
    if (!Object.keys(amounts).length) { setErr(t('cash.snapshot.errNone')); return }
    setErr(''); setBusy(true)
    try { await api('/api/cash/snapshot', { method: 'PUT', json: { as_of: asOf, amounts } }); onDone() }
    catch (x) { setErr(t(errKey(x))); setBusy(false) }
  }

  return (
    <form onSubmit={save} className="space-y-3">
      <p className="text-sm text-slate-700">{t('cash.snapshot.hint')}</p>
      <div className="grid grid-cols-3 gap-2">
        {CURRENCIES.map((c) => (
          <Field key={c} label={c}><Input inputMode="decimal" value={vals[c]} onChange={(e) => setVals({ ...vals, [c]: e.target.value })} /></Field>
        ))}
      </div>
      <Field label={t('cash.snapshot.asOf')}><Input type="date" required max={todayTr()} value={asOf} onChange={(e) => setAsOf(e.target.value)} /></Field>
      {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
      <Button type="submit" disabled={busy}>{t('cash.snapshot.save')}</Button>
    </form>
  )
}
