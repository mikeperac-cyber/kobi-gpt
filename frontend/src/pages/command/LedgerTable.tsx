import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { formatMoney, formatNumber } from '../../i18n/format'

interface Row {
  id: string; name_tr: string; currency: string; unit_cost: number | null; list_price: number | null
  price_floor: number | null; margin_pct: number | null; below_floor: boolean
}
export interface LedgerData { rows: Row[]; missing_cost: number; low_margin: number }

export default function LedgerTable({ data }: { data: LedgerData }) {
  const { t } = useTranslation()
  const money = (v: number | null, cur: string): ReactNode =>
    v == null ? <Link to="/products" className="underline" aria-label={t('command.ledger.enter')}>—</Link> : formatMoney(v, cur)
  if (!data.rows.length) return <p className="text-slate-700">{t('command.ledger.empty')}</p>
  return (
    <div className="space-y-2">
      <div className="overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead>
            <tr className="border-b border-slate-200">
              {(['product', 'cost', 'listPrice', 'floor', 'margin'] as const).map((c) => <th key={c} scope="col" className="py-2 pr-3 font-semibold">{t(`command.ledger.${c}`)}</th>)}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((r) => (
              <tr key={r.id} className="border-b border-slate-100 align-top">
                <th scope="row" className="py-2 pr-3 font-semibold">{r.name_tr}</th>
                <td className="py-2 pr-3">{money(r.unit_cost, r.currency)}</td>
                <td className="py-2 pr-3">{money(r.list_price, r.currency)}</td>
                <td className="py-2 pr-3">{money(r.price_floor, r.currency)}</td>
                <td className="py-2 pr-3">
                  {r.margin_pct == null ? <Link to="/products" className="underline" aria-label={t('command.ledger.enter')}>—</Link> : t('command.ledger.marginPct', { n: formatNumber(r.margin_pct) })}
                  {r.margin_pct != null && r.margin_pct < 0 && <span className="block font-semibold text-amber-800">⚠ {t('command.ledger.negative')}</span>}
                  {r.below_floor && <span className="block font-semibold text-amber-800">⚠ {t('command.ledger.belowFloor')}</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-sm text-slate-700">{t('command.ledger.note')}</p>
    </div>
  )
}
