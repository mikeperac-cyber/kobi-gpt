import { useTranslation } from 'react-i18next'
import Badge from '../../components/ui/Badge'
import Card from '../../components/ui/Card'
import { formatMoney } from '../../i18n/format'
import { monthName, type Amounts, type Month } from './types'

/** One row of a month card: every currency as itself, then an estimated lira total when it differs. */
function Line({ label, amounts, tryTotal, bad }: { label: string; amounts: Amounts | null; tryTotal: number | null; bad?: boolean }) {
  const { t } = useTranslation()
  const entries = Object.entries(amounts ?? {})
  const foreign = entries.some(([c]) => c !== 'TRY')
  return (
    <div className="flex items-start justify-between gap-3">
      <dt className="text-slate-700">{label}</dt>
      <dd className={`text-right font-semibold ${bad ? 'text-brand' : ''}`}>
        {amounts === null ? <span className="font-normal text-sm text-slate-600">{t('cash.noBalance')}</span>
          : entries.length === 0 ? '—'
          : entries.map(([c, v]) => <span key={c} className="block">{formatMoney(v, c)}</span>)}
        {foreign && tryTotal != null && <span className="block text-sm font-normal text-slate-700">{t('cash.approx', { amount: formatMoney(tryTotal, 'TRY') })}</span>}
      </dd>
    </div>
  )
}

export default function MonthCards({ months }: { months: Month[] }) {
  const { t } = useTranslation()
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      {months.map((m, i) => (
        <Card key={m.month} className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="font-semibold">{monthName(m.month)}{i === 0 && <span className="font-normal text-slate-700"> ({t('cash.remainingMonth')})</span>}</h3>
            <Badge>{t('cash.estimated')}</Badge>
          </div>
          <dl className="space-y-2 text-sm">
            <Line label={t('cash.in')} amounts={m.in} tryTotal={m.in_try} />
            <Line label={t('cash.out')} amounts={m.out} tryTotal={m.out_try} />
            <Line label={t('cash.net')} amounts={m.net} tryTotal={m.net_try} bad={Object.values(m.net).some((v) => v < 0)} />
            <Line label={t('cash.balance')} amounts={m.balance} tryTotal={m.balance_try} bad={Object.values(m.balance ?? {}).some((v) => v < 0)} />
          </dl>
        </Card>
      ))}
    </div>
  )
}
