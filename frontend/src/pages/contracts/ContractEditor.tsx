import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router-dom'
import { api, ApiError } from '../../api/client'
import Button from '../../components/ui/Button'
import Field from '../../components/ui/Field'
import Input from '../../components/ui/Input'
import Modal from '../../components/ui/Modal'
import Select from '../../components/ui/Select'
import { PageSkeleton } from '../../components/ui/Skeleton'
import { numToInput, parseLocaleNumber } from '../../i18n/format'
import { CHOICES, NUMERIC, type Check, type Contract, type FieldValue } from './types'

const toForm = (f: Record<string, FieldValue>) =>
  Object.fromEntries(Object.entries(f).map(([k, v]) => [k, NUMERIC.has(k) ? numToInput(v as number | null) : v == null ? '' : String(v)]))

export default function ContractEditor() {
  const { t } = useTranslation()
  const { id } = useParams()
  const [doc, setDoc] = useState<Contract | null>(null)
  const [form, setForm] = useState<Record<string, string>>({})
  const [dirty, setDirty] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const show = (c: Contract) => { setDoc(c); setForm(toForm(c.fields)); setDirty(false) }
  const fail = (x: unknown) => setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network'))

  useEffect(() => { api<Contract>(`/api/contracts/${id}`).then(show).catch(fail) }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!doc) return <PageSkeleton error={err} />
  const final = doc.status === 'final'
  const allOk = doc.checks.every((c) => c.ok)
  const fieldName = (f: string) => t(`contracts.fields.${f}`)
  const checkText = (c: Check) => c.code === 'required'
    ? (c.ok ? t('contracts.checks.required.ok') : t('contracts.checks.required.fail', { field: fieldName(c.field ?? '') }))
    : t(`contracts.checks.${c.code}.${c.ok ? 'ok' : 'fail'}`)

  async function save() {
    setMsg(''); setErr('')
    const fields = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, NUMERIC.has(k) ? (v.trim() ? parseLocaleNumber(v) : null) : v]))
    try { show(await api<Contract>(`/api/contracts/${id}`, { method: 'PATCH', json: { fields } })); setMsg(t('contracts.saved')) } catch (x) { fail(x) }
  }
  async function makeFinal() {
    setConfirm(false); setErr('')
    try { show(await api<Contract>(`/api/contracts/${id}/final`, { method: 'POST' })) } catch (x) { fail(x) }
  }

  return (
    <section className="space-y-4">
      <Link to={`/leads/${doc.lead_id}`} className="underline text-sm">{t('contracts.back')}</Link>
      <h1 className="text-2xl font-semibold">{t(`contracts.kinds.${doc.kind}`)} · {t(`contracts.status.${doc.status}`)}</h1>
      <p className="rounded-lg border border-line bg-cream px-3 py-2 text-sm">{t('contracts.fixedLine')}</p>
      {!doc.template_reviewed && <p role="status" className="rounded-md bg-amber-50 border border-amber-300 p-3 text-sm font-semibold">{t('contracts.unreviewed')}</p>}
      {final && <p role="status" className="rounded-md bg-slate-100 p-3">{t('contracts.finalDone')}</p>}
      {doc.notes && <p className="text-sm"><span className="font-semibold">{t('contracts.notesRead')}: </span>{doc.notes}</p>}

      <div className="grid gap-4 lg:grid-cols-[1fr_minmax(0,360px)]">
        <div className="rounded-lg border border-line bg-white p-4 grid gap-3 sm:grid-cols-2">
          <h2 className="text-lg font-semibold sm:col-span-2">{t('contracts.fieldsTitle')}</h2>
          {Object.keys(doc.fields).map((k) => (
            <Field key={k} label={fieldName(k)}>
              {CHOICES[k] ? (
                <Select value={form[k] ?? ''} disabled={final} onChange={(e) => { setForm({ ...form, [k]: e.target.value }); setDirty(true) }}>
                  {(k === 'governing_law' && doc.kind === 'nda' ? ['tr'] : CHOICES[k]).map((c) => <option key={c} value={c}>{k === 'incoterm' ? c : t(`contracts.choices.${k}.${c}`)}</option>)}
                </Select>
              ) : (
                <Input value={form[k] ?? ''} disabled={final} type={k === 'contract_date' ? 'date' : 'text'} inputMode={NUMERIC.has(k) ? 'decimal' : undefined}
                  maxLength={300} onChange={(e) => { setForm({ ...form, [k]: e.target.value }); setDirty(true) }} />
              )}
            </Field>
          ))}
          {!final && (
            <div className="sm:col-span-2 flex flex-wrap items-center gap-3">
              <Button type="button" onClick={() => void save()}>{t('contracts.save')}</Button>
              {msg && <p role="status" className="text-sm">{msg}</p>}
            </div>
          )}
        </div>

        <div className="rounded-lg border border-line bg-white p-4 space-y-3">
          <h2 className="text-lg font-semibold">{t('contracts.checksTitle')}</h2>
          <ul className="space-y-1">
            {doc.checks.map((c, i) => (
              <li key={`${c.code}-${c.field ?? i}`} className={c.ok ? 'text-green-800' : 'text-red-800 font-semibold'}>
                <span aria-hidden="true">{c.ok ? '✓' : '✗'} </span>{checkText(c)}
              </li>
            ))}
          </ul>
          {allOk && !dirty
            ? <a href={`/api/contracts/${doc.id}/pdf`} className="min-h-11 inline-flex items-center px-4 rounded-md font-semibold border border-slate-300 bg-white">{t(final ? 'contracts.pdf' : 'contracts.pdfDraft')}</a>
            : <p className="text-sm text-slate-700">{t('contracts.pdfHint')}</p>}
          {!final && <Button type="button" variant="secondary" disabled={!allOk || dirty} onClick={() => setConfirm(true)}>{t('contracts.final')}</Button>}
        </div>
      </div>
      {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
      {confirm && (
        <Modal title={t('contracts.final')} onClose={() => setConfirm(false)}>
          <p>{t('contracts.finalConfirm')}</p>
          <div className="mt-3 flex gap-2">
            <Button type="button" onClick={() => void makeFinal()}>{t('contracts.finalYes')}</Button>
            <Button type="button" variant="secondary" onClick={() => setConfirm(false)}>{t('contracts.cancel')}</Button>
          </div>
        </Modal>
      )}
    </section>
  )
}
