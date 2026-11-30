import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api/client'
import Card from '../../components/ui/Card'
import { formatNumber } from '../../i18n/format'

type Week = { week: string; views: number; rfqs: number; conversion_pct: number | null }

/** Storefront visits and buyer requests per week (last 8). Counters only: no cookies, no tracker. */
export default function StatsPanel() {
  const { t } = useTranslation()
  const [weeks, setWeeks] = useState<Week[] | null>(null)
  useEffect(() => { api<{ weeks: Week[] }>('/api/storefronts/mine/analytics').then((r) => setWeeks(r.weeks)).catch(() => setWeeks(null)) }, [])
  if (!weeks) return null
  const max = Math.max(1, ...weeks.map((w) => w.views))
  const empty = weeks.every((w) => !w.views && !w.rfqs)
  return (
    <Card className="space-y-3">
      <h2 className="text-lg font-semibold">{t('dashboard.stats.title')}</h2>
      {empty ? <p className="text-slate-700">{t('dashboard.stats.none')}</p> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left">
              <th className="py-1 pr-3">{t('dashboard.stats.week')}</th><th className="py-1 pr-3">{t('dashboard.stats.views')}</th>
              <th className="py-1 pr-3">{t('dashboard.stats.rfqs')}</th><th className="py-1">{t('dashboard.stats.conversion')}</th>
            </tr></thead>
            <tbody>
              {weeks.map((w) => (
                <tr key={w.week} className="border-t border-slate-200">
                  <td className="py-1 pr-3 whitespace-nowrap">{t('dashboard.stats.weekLabel', { n: Number(w.week.slice(-2)) })}</td>
                  <td className="py-1 pr-3 w-1/2">
                    <div className="flex items-center gap-2">
                      <div className="h-3 rounded bg-navy" style={{ width: `${(w.views / max) * 100}%`, minWidth: w.views ? 4 : 0 }} aria-hidden="true" />
                      <span>{formatNumber(w.views)}</span>
                    </div>
                  </td>
                  <td className="py-1 pr-3">{formatNumber(w.rfqs)}</td>
                  <td className="py-1">{w.conversion_pct == null ? '—' : t('dashboard.stats.pct', { v: formatNumber(w.conversion_pct) })}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-sm text-slate-600">{t('dashboard.stats.how')}</p>
    </Card>
  )
}
