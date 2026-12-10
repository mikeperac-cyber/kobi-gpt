import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../../api/client'
import Flag from '../../components/Flag'

export interface SavedSearch {
  id: string; product_name: string; country: string; buyer_type: string; active: boolean; paused: boolean
  last_result: 'found' | 'nothing_new' | 'no_credits' | 'error' | 'running' | null; last_found: number; last_job_id: string | null
}

/** The company's weekly buyer searches (paid plans): last result in plain words, a switch, a link to the results. */
export default function WeeklySearches() {
  const { t } = useTranslation()
  const [rows, setRows] = useState<SavedSearch[]>([])
  const [err, setErr] = useState('')
  const load = useCallback(() => api<SavedSearch[]>('/api/saved-searches').then(setRows).catch(() => undefined), [])
  useEffect(() => { void load() }, [load])

  async function toggle(s: SavedSearch) {
    setErr('')
    try { await api(`/api/saved-searches/${s.id}`, { method: 'PATCH', json: { active: !s.active } }); await load() }
    catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
  }

  if (rows.length === 0) return null
  const status = (s: SavedSearch) => s.paused ? 'paused' : s.last_result ?? 'none'
  return (
    <section className="space-y-2">
      <h3 className="font-semibold">{t('leads.finder.weekly.title')}</h3>
      <ul className="space-y-2">
        {rows.map((s) => (
          <li key={s.id} className="border border-slate-200 rounded-md p-3 flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 min-h-11 cursor-pointer">
              <input type="checkbox" className="w-5 h-5" checked={s.active} onChange={() => void toggle(s)}
                aria-label={`${t('leads.finder.weekly.switch')}: ${s.product_name}`} />
              <span className="font-semibold">{s.product_name}</span>
              <Flag country={s.country} />
              <span className="text-sm">{t(`leads.finder.types.${s.buyer_type}`, { defaultValue: s.buyer_type })}</span>
            </label>
            {s.active && <span className="text-sm text-slate-700">{t(`leads.finder.weekly.status.${status(s)}`, { count: s.last_found })}</span>}
            {s.last_job_id && <Link className="text-sm underline ml-auto" to={`/leads?find=${s.last_job_id}`}>{t('leads.finder.weekly.results')}</Link>}
          </li>
        ))}
      </ul>
      {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
    </section>
  )
}
