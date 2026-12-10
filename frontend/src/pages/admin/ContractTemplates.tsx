import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import Field from '../../components/ui/Field'
import Input from '../../components/ui/Input'
import { formatDate } from '../../i18n/format'

type Row = { kind: string; version: number; title: Record<string, string>; reviewed: boolean; reviewed_at: string | null; note: string | null }

export default function ContractTemplates() {
  const { t, i18n } = useTranslation()
  const [rows, setRows] = useState<Row[]>([])
  const [notes, setNotes] = useState<Record<string, string>>({})
  const [err, setErr] = useState('')
  const load = useCallback(() => api<Row[]>('/api/admin/contract-templates').then(setRows)
    .catch((x) => setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network'))), [t])
  useEffect(() => { void load() }, [load])

  async function act(r: Row, review: boolean) {
    setErr('')
    const path = `/api/admin/contract-templates/${r.kind}/${r.version}/review`
    try {
      await api(path, review ? { method: 'PUT', json: { note: notes[r.kind] ?? '' } } : { method: 'DELETE' })
      await load()
    } catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
  }

  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">{t('contracts.admin.title')}</h1>
      <p className="text-sm text-slate-700">{t('contracts.admin.intro')}</p>
      {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
      <ul className="space-y-3">
        {rows.map((r) => (
          <li key={r.kind} className="rounded-lg border border-line bg-white p-4 space-y-2">
            <p className="font-semibold">{r.title[i18n.language] ?? r.title.tr} · v{r.version}{' '}
              <Badge>{t(r.reviewed ? 'contracts.admin.reviewed' : 'contracts.admin.unreviewed')}</Badge></p>
            {r.reviewed ? (
              <>
                <p className="text-sm">{r.note} · {r.reviewed_at && formatDate(r.reviewed_at)}</p>
                <Button type="button" variant="secondary" onClick={() => void act(r, false)}>{t('contracts.admin.unapprove')}</Button>
              </>
            ) : (
              <div className="flex flex-wrap items-end gap-2">
                <Field label={t('contracts.admin.note')}>
                  <Input value={notes[r.kind] ?? ''} maxLength={300} onChange={(e) => setNotes({ ...notes, [r.kind]: e.target.value })} />
                </Field>
                <Button type="button" disabled={!(notes[r.kind] ?? '').trim()} onClick={() => void act(r, true)}>{t('contracts.admin.approve')}</Button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}
