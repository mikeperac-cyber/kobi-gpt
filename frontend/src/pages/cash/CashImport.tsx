import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import Field from '../../components/ui/Field'
import Input from '../../components/ui/Input'
import Select from '../../components/ui/Select'
import { CURRENCIES, type Kind } from './types'

interface Preview { file_id: string; headers: string[]; rows: string[][]; total: number; mapping: Record<string, string | null> }
const FIELDS = ['counterparty', 'amount', 'due_date', 'currency', 'issue_date', 'invoice_no', 'description'] as const
const REQUIRED = ['counterparty', 'amount', 'due_date']

export default function CashImport({ kind, onDone, onCancel }: { kind: Kind; onDone(): void; onCancel(): void }) {
  const { t } = useTranslation()
  const [pv, setPv] = useState<Preview | null>(null)
  const [map, setMap] = useState<Record<string, string>>({})
  const [what, setWhat] = useState<Kind>(kind)
  const [cur, setCur] = useState('TRY')
  const [res, setRes] = useState<{ imported: number; skipped_duplicates: number; skipped_zero: number } | null>(null)
  const [bad, setBad] = useState<{ row: number; reason?: string }[]>([])
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const fail = (x: unknown) => setErr(t(x instanceof ApiError ? x.messageKey : 'errors.network'))

  async function pick(f: File) {
    setErr(''); setBad([]); setRes(null)
    if (f.size > 2 * 1024 * 1024) { setErr(t('errors.file_too_large')); return }
    const fd = new FormData()
    fd.append('file', f)
    try {
      const p = await api<Preview>('/api/cash/import/preview', { method: 'POST', body: fd })
      setPv(p)
      setMap(Object.fromEntries(FIELDS.map((k) => [k, p.mapping[k] ?? ''])))
    } catch (x) { fail(x) }
  }

  async function run(e: FormEvent) {
    e.preventDefault()
    if (!pv) return
    setErr(''); setBad([]); setBusy(true)
    const mapping = Object.fromEntries(FIELDS.map((k) => [k, map[k] || null]))
    try {
      setRes(await api('/api/cash/import', { method: 'POST', json: { file_id: pv.file_id, kind: what, mapping, default_currency: cur } }))
      setPv(null)
      onDone()
    } catch (x) {
      if (x instanceof ApiError && x.code === 'import_rows_invalid') setBad(x.rows)
      else fail(x)
    }
    setBusy(false)
  }

  return (
    <Card className="space-y-4">
      <h2 className="text-lg font-semibold">{t('cash.import.title')}</h2>
      {!pv && !res && (
        <>
          <p className="text-sm text-slate-700">{t('cash.import.intro')}</p>
          <Field label={t('cash.import.file')}><Input type="file" accept=".csv,.xlsx,text/csv" onChange={(e) => e.target.files?.[0] && void pick(e.target.files[0])} /></Field>
        </>
      )}
      {pv && (
        <form onSubmit={run} className="space-y-4">
          <div>
            <h3 className="font-semibold mb-1">{t('cash.import.previewTitle', { n: pv.total })}</h3>
            <div className="overflow-x-auto border border-slate-200 rounded-md">
              <table className="text-sm w-full">
                <thead><tr>{pv.headers.map((h) => <th key={h} className="text-left px-2 py-1 bg-slate-50 whitespace-nowrap">{h}</th>)}</tr></thead>
                <tbody>{pv.rows.map((r, i) => <tr key={i} className="border-t border-slate-100">{r.map((c, j) => <td key={j} className="px-2 py-1 whitespace-nowrap">{c}</td>)}</tr>)}</tbody>
              </table>
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t('cash.import.kind')}>
              <Select value={what} onChange={(e) => setWhat(e.target.value as Kind)}>{(['receivable', 'payable'] as const).map((k) => <option key={k} value={k}>{t(`cash.kind.${k}`)}</option>)}</Select>
            </Field>
            <Field label={t('cash.import.currency')}><Select value={cur} onChange={(e) => setCur(e.target.value)}>{CURRENCIES.map((c) => <option key={c}>{c}</option>)}</Select></Field>
          </div>
          <div>
            <h3 className="font-semibold mb-2">{t('cash.import.mapTitle')}</h3>
            <div className="grid sm:grid-cols-2 gap-3">
              {FIELDS.map((k) => (
                <Field key={k} label={`${t(`cash.import.fields.${k}`)}${REQUIRED.includes(k) ? ` (${t('cash.import.required')})` : ''}`}>
                  <Select value={map[k] ?? ''} onChange={(e) => setMap({ ...map, [k]: e.target.value })}>
                    <option value="">{t('cash.import.none')}</option>
                    {pv.headers.map((h) => <option key={h} value={h}>{h}</option>)}
                  </Select>
                </Field>
              ))}
            </div>
          </div>
          {bad.length > 0 && (
            <div role="alert" className="space-y-1">
              <h3 className="font-semibold text-brand">{t('cash.import.errorsTitle')}</h3>
              <ul className="list-disc pl-5 text-sm">{bad.map((x) => <li key={x.row}>{t('cash.import.row', { row: x.row })}: {t(`errors.import_reason_${x.reason ?? 'invalid_row'}`)}</li>)}</ul>
            </div>
          )}
          {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={busy || REQUIRED.some((k) => !map[k])}>{t('cash.import.run')}</Button>
            <Button type="button" variant="secondary" onClick={onCancel}>{t('common.cancel')}</Button>
          </div>
        </form>
      )}
      {!pv && err && <p role="alert" className="text-brand font-semibold">{err}</p>}
      {res && (
        <div role="status" className="font-semibold space-y-1">
          <p>{t('cash.import.result', { imported: res.imported, skipped: res.skipped_duplicates })}</p>
          {res.skipped_zero > 0 && <p>{t('cash.import.resultZero', { n: res.skipped_zero })}</p>}
        </div>
      )}
      {!pv && <Button variant="secondary" onClick={onCancel}>{res ? t('common.close') : t('common.cancel')}</Button>}
    </Card>
  )
}
