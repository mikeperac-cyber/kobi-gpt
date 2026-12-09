import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../api/client'
import Button from './ui/Button'
import Field from './ui/Field'
import Textarea from './ui/Textarea'

/** "The app drafts, you check": paste or dictate free text, the AI fills the form below; nothing is saved here. */
export default function PasteDraft<T>({ form, hint, onDraft }: { form: 'lead' | 'money_item'; hint: string; onDraft(d: T): void }) {
  const { t } = useTranslation()
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState<'filled' | 'failed' | 'short' | ''>('')
  const go = async () => {
    if (text.trim().length < 5) return setNote('short')
    setBusy(true); setNote('')
    try {
      const r = await api<{ draft: T; source: string }>(`/api/drafts/${form}`, { method: 'POST', json: { text: text.trim() } })
      if (r.source === 'llm') { onDraft(r.draft); setNote('filled') } else setNote('failed')
    } catch { setNote('failed') }
    setBusy(false)
  }
  return (
    <div className="rounded-lg border border-line bg-cream p-3 space-y-2">
      <Field label={t('pasteDraft.label')} hint={hint}>
        <Textarea voice rows={3} maxLength={3000} value={text} onChange={(e) => { setText(e.target.value); setNote('') }} />
      </Field>
      <Button type="button" variant="secondary" disabled={busy} onClick={() => void go()}>
        {busy ? t('pasteDraft.working') : t('pasteDraft.fill')}
      </Button>
      {note && <p role="status" className="text-sm">{t(`pasteDraft.${note}`)}</p>}
    </div>
  )
}
