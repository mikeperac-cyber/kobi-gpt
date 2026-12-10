import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import { formatDate } from '../../i18n/format'
import type { FollowupDue, Message } from './types'

// Shown on a buyer who has not answered: the producer asks for the draft, then approves it in the queue.
export default function FollowupCard({ lead, due, onDraft }: { lead: string; due: FollowupDue; onDraft: (m: Message) => void }) {
  const { t } = useTranslation()
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  async function prepare() {
    setBusy(true); setErr('')
    try { onDraft(await api<Message>(`/api/leads/${lead}/followup`, { method: 'POST' })) }
    catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
    setBusy(false)
  }

  return (
    <Card className="space-y-3">
      <h2 className="text-lg font-semibold">{t('leads.followup.title')}</h2>
      <p>{t('leads.followup.body', { date: formatDate(due.since) })}</p>
      <p className="text-sm text-slate-700">{t('leads.followup.checkFirst')}</p>
      {due.step === 2 && <p className="text-sm font-semibold">{t('leads.followup.last')}</p>}
      <Button onClick={() => void prepare()} disabled={busy}>{busy ? t('leads.detail.preparing') : t('leads.followup.prepare')}</Button>
      {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
    </Card>
  )
}
