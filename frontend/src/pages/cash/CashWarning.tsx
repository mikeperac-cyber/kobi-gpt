import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import Card from '../../components/ui/Card'
import { fmtAmounts, monthName, type Forecast } from './types'

/** Dashboard card: only appears when the forecast says cash runs short. Any failure just hides it. */
export default function CashWarning() {
  const { t } = useTranslation()
  const [sc, setSc] = useState<Forecast['short_cash']>(null)
  useEffect(() => { api<Forecast>('/api/cash/forecast').then((f) => setSc(f.short_cash)).catch(() => undefined) }, [])
  if (!sc) return null
  const amount = sc.amount_try != null ? fmtAmounts({ TRY: sc.amount_try }) : fmtAmounts(Object.fromEntries(Object.entries(sc.amounts).filter(([, v]) => v < 0)))
  return (
    <Card role="status" className="border-amber-400 bg-amber-50 space-y-1">
      <h2 className="font-semibold">⚠ {t('cash.dashboard.short')}</h2>
      <p>{t('cash.dashboard.detail', { month: monthName(sc.month), amount })} ({t('cash.estimated')})</p>
      <Link to="/cash" className="min-h-11 inline-flex items-center underline font-semibold">{t('cash.dashboard.open')} →</Link>
    </Card>
  )
}
