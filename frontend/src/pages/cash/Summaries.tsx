import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import Card from '../../components/ui/Card'
import { formatDate, formatMoney } from '../../i18n/format'
import { fmtAmounts, type Forecast } from './types'

const li = 'flex flex-wrap justify-between gap-x-3 text-sm'

/** Overdue receivables, the next 14 days, and the "possible, not counted" money: three short disclosure blocks. */
export default function Summaries({ f }: { f: Forecast }) {
  const { t } = useTranslation()
  const od = f.overdue_receivables
  // payable rows carry due_date, recurring rows carry date; one sorted list for the owner
  const soon = f.due_soon.items
    .map((r) => (r.kind === 'payable' ? { key: `p${r.id}`, name: r.counterparty, date: r.due_date, amount: r.remaining, currency: r.currency, overdue: r.overdue }
      : { key: `r${r.name}${r.date}`, name: r.name, date: r.date, amount: r.amount, currency: r.currency, overdue: false }))
    .sort((a, b) => a.date.localeCompare(b.date))
  const { deals, quotes } = f.possible
  return (
    <Card className="space-y-3">
      <details>
        <summary className="min-h-11 flex items-center cursor-pointer font-semibold">
          {t('cash.overdue')}: {od.items.length ? t('cash.overdueLine', { count: od.items.length, amount: fmtAmounts(od.totals) }) : t('cash.overdueNone')}
        </summary>
        <ul className="space-y-1 pb-2">
          {od.items.map((r) => <li key={r.id} className={li}><span>{r.counterparty} · {formatDate(r.due_date)}</span><span>{formatMoney(r.remaining, r.currency)}</span></li>)}
        </ul>
      </details>
      <details>
        <summary className="min-h-11 flex items-center cursor-pointer font-semibold">
          {t('cash.dueSoon')}: {soon.length ? t('cash.dueSoonLine', { count: soon.length, amount: fmtAmounts(f.due_soon.totals) }) : t('cash.dueSoonNone')}
        </summary>
        <ul className="space-y-1 pb-2">
          {soon.map((r) => <li key={r.key} className={li}><span>{r.name} · {formatDate(r.date)}{r.overdue && <strong className="ml-2 text-brand">{t('cash.status.overdue')}</strong>}</span><span>{formatMoney(r.amount, r.currency)}</span></li>)}
        </ul>
      </details>
      <details>
        <summary className="min-h-11 flex items-center cursor-pointer font-semibold">
          {t('cash.possible')}: {deals.length + quotes.length ? t('cash.possibleLine', { deals: deals.length, quotes: quotes.length }) : t('cash.possibleNone')}
        </summary>
        <div className="space-y-1 pb-2">
          <p className="text-sm text-slate-700">{t('cash.possibleHint')}</p>
          <ul className="space-y-1">
            {deals.map((d) => (
              <li key={d.lead_id} className={li}>
                <Link to={`/leads/${d.lead_id}`} className="underline">{t('cash.possibleDeal')}: {d.company_name}</Link><span>{formatMoney(d.deal_value, d.deal_currency)}</span>
              </li>
            ))}
            {quotes.map((q) => (
              <li key={q.quote_id} className={li}>
                <Link to={`/leads/${q.lead_id}`} className="underline">{t('cash.possibleQuote')} · {t('cash.validUntil', { date: formatDate(q.valid_until) })}</Link><span>{formatMoney(q.total, q.currency)}</span>
              </li>
            ))}
          </ul>
        </div>
      </details>
    </Card>
  )
}
