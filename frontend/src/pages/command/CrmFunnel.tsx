import { Fragment } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { formatMoney, formatNumber } from '../../i18n/format'

export interface CrmData {
  stages: { stage: string; count: number }[]
  closed: number
  won_totals: { currency: string; amount: number }[]
}

export default function CrmFunnel({ data }: { data: CrmData }) {
  const { t } = useTranslation()
  return (
    <div className="space-y-3">
      <ol className="flex flex-wrap items-stretch gap-2">
        {data.stages.map((s, i) => (
          <Fragment key={s.stage}>
            {i > 0 && <li aria-hidden className="hidden sm:flex items-center text-slate-600">→</li>}
            <li className="flex-1 min-w-32 rounded-md bg-slate-50 border border-slate-200 p-3">
              <p className="text-2xl font-bold">{formatNumber(s.count)}</p>
              <p className="text-sm text-slate-700">{t(`command.crm.stages.${s.stage}`)}</p>
            </li>
          </Fragment>
        ))}
      </ol>
      <p className="text-sm text-slate-700">{t('command.crm.closed', { count: data.closed })}</p>
      <p className="text-sm">
        <span className="font-semibold">{t('command.crm.won')}: </span>
        {data.won_totals.length ? data.won_totals.map((w) => formatMoney(w.amount, w.currency)).join(' · ') : '—'}
      </p>
      <Link to="/pipeline" className="inline-flex min-h-11 items-center underline font-semibold">{t('command.crm.open')}</Link>
    </div>
  )
}
