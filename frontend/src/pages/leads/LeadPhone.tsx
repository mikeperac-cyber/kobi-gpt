import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import Button from '../../components/ui/Button'
import Input from '../../components/ui/Input'
import type { Lead } from './types'

/** The buyer's phone (also their WhatsApp), editable in place; the server normalises it to +<digits>. */
export default function LeadPhone({ lead, onSaved }: { lead: Lead; onSaved(l: Lead): void }) {
  const { t } = useTranslation()
  const [value, setValue] = useState<string | null>(null) // null = not editing
  const [err, setErr] = useState('')

  async function save(e: FormEvent) {
    e.preventDefault(); setErr('')
    try {
      const l = await api<Lead>(`/api/leads/${lead.id}/phone`, { method: 'PATCH', json: { phone: value } })
      onSaved({ ...lead, phone: l.phone }); setValue(null)
    } catch (x) { setErr(x instanceof ApiError && x.status !== 422 ? t(x.messageKey) : t('leads.csv.reasons.bad_phone')) }
  }

  if (value === null) return (
    <span className="inline-flex items-center gap-2">
      {lead.phone || '—'}
      <button type="button" className="underline min-h-11" onClick={() => setValue(lead.phone ?? '')}>
        {t(lead.phone ? 'leads.detail.editPhone' : 'leads.detail.addPhone')}
      </button>
    </span>
  )
  return (
    <form onSubmit={save} className="flex flex-wrap items-center gap-2">
      <Input type="tel" maxLength={40} value={value} onChange={(e) => setValue(e.target.value)} aria-label={t('leads.detail.phone')} className="max-w-56" />
      <Button type="submit">{t('common.save')}</Button>
      <Button type="button" variant="secondary" onClick={() => setValue(null)}>{t('common.cancel')}</Button>
      {err && <p role="alert" className="text-brand font-semibold w-full">{err}</p>}
    </form>
  )
}
