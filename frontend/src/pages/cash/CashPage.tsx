import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api/client'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import Modal from '../../components/ui/Modal'
import { PageSkeleton } from '../../components/ui/Skeleton'
import { formatDate, formatNumber } from '../../i18n/format'
import CashImport from './CashImport'
import FinanceAdvisor from './FinanceAdvisor'
import { ItemForm } from './ItemForm'
import ItemList from './ItemList'
import MonthCards from './MonthCards'
import RecurringList from './RecurringList'
import SnapshotForm from './SnapshotForm'
import Summaries from './Summaries'
import { errKey, fmtAmounts, monthName, type Forecast, type Kind } from './types'

type Tab = Kind | 'recurring'
const TABS: Tab[] = ['receivable', 'payable', 'recurring']

export default function CashPage() {
  const { t } = useTranslation()
  const [f, setF] = useState<Forecast | null>(null)
  const [err, setErr] = useState('')
  const [notice, setNotice] = useState('')
  const [rev, setRev] = useState(0)
  const [tab, setTab] = useState<Tab>('receivable')
  const [modal, setModal] = useState<'add' | 'cash' | null>(null)
  const [importing, setImporting] = useState(false)

  const load = useCallback(() => {
    api<Forecast>('/api/cash/forecast').then((d) => { setF(d); setErr('') }).catch((x) => setErr(errKey(x)))
  }, [])
  useEffect(() => { load() }, [load, rev])
  // every change (add, pay, import, ...) lands here; a conflict message is shown and the data reloaded
  const changed = (n?: string) => { setModal(null); setNotice(n ?? ''); setRev((v) => v + 1) }

  if (!f) return <PageSkeleton error={err ? t(err) : undefined} />
  const sc = f.short_cash
  const snap = f.snapshot
  const rate = f.rates
  const num = (n: number) => formatNumber(Math.round(n * 100) / 100)
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold">{t('cash.title')}</h1>
        <div className="flex gap-2">
          <Button onClick={() => setModal('add')}>{t('cash.add')}</Button>
          <Button variant="secondary" onClick={() => setImporting(true)}>{t('cash.importButton')}</Button>
        </div>
      </div>
      <p className="text-slate-700">{t('cash.intro')}</p>
      <FinanceAdvisor />
      {err && <p role="alert" className="text-brand font-semibold">{t(err)}</p>}
      {notice && <p role="alert" className="rounded-md bg-red-50 text-brand font-semibold p-3">{notice}</p>}

      <div className="flex flex-wrap items-center gap-x-3">
        <p className="font-semibold">
          {snap ? <>{t('cash.cashOnHand')}: {fmtAmounts(snap.amounts)} <span className="font-normal text-slate-700">({formatDate(snap.as_of)})</span></> : t('cash.cashOnHandNone')}
        </p>
        <Button variant="secondary" onClick={() => setModal('cash')}>{snap ? t('cash.update') : t('cash.enterCash')}</Button>
      </div>
      {f.snapshot_stale && <p role="status" className="rounded-md bg-amber-50 border border-amber-300 p-3 text-sm">{t('cash.stale')}</p>}

      {importing && <CashImport kind={tab === 'payable' ? 'payable' : 'receivable'} onDone={() => changed()} onCancel={() => setImporting(false)} />}

      <MonthCards months={f.months} />
      {sc && (
        <p role="status" className="rounded-md bg-amber-50 border border-amber-400 p-3 font-semibold">
          ⚠ {t('cash.shortCash', { month: monthName(sc.month), amount: sc.amount_try != null ? fmtAmounts({ TRY: sc.amount_try }) : fmtAmounts(Object.fromEntries(Object.entries(sc.amounts).filter(([, v]) => v < 0))) })}
          {' '}<span className="font-normal">({t('cash.estimated')})</span>
        </p>
      )}
      <Summaries f={f} />

      <Card className="space-y-3">
        <div role="tablist" className="flex flex-wrap gap-1 border-b border-slate-200">
          {TABS.map((k) => (
            <button key={k} role="tab" type="button" aria-selected={tab === k} onClick={() => setTab(k)}
              className={`min-h-11 px-4 text-sm ${tab === k ? 'font-bold border-b-2 border-accent' : 'text-slate-700'}`}>{t(`cash.tabs.${k}`)}</button>
          ))}
        </div>
        <div role="tabpanel">
          {tab === 'recurring'
            ? <RecurringList rev={rev} adding={modal === 'add'} onClose={() => setModal(null)} onDone={changed} />
            : <ItemList kind={tab} rev={rev} onDone={changed} />}
        </div>
      </Card>

      <div className="space-y-2 text-sm text-slate-700">
        <p>{rate
          ? <>{t('cash.rate', { date: formatDate(rate.date), eur: `${num(rate.EUR.buy)} / ${num(rate.EUR.sell)} TL`, usd: `${num(rate.USD.buy)} / ${num(rate.USD.sell)} TL` })} {t('cash.rateHint')}</>
          : t('cash.noRate')}</p>
        <details>
          <summary className="min-h-11 flex items-center cursor-pointer font-semibold">{t('cash.howTitle')}</summary>
          <ul className="list-disc pl-5 space-y-1 pb-2">{[1, 2, 3, 4, 5, 6, 7].map((n) => <li key={n}>{t(`cash.how.r${n}`)}</li>)}</ul>
        </details>
        <p className="font-semibold">{t('cash.notInvoice')}</p>
      </div>

      {modal === 'add' && tab !== 'recurring' && <Modal title={t('cash.form.addTitle')} onClose={() => setModal(null)}><ItemForm kind={tab} onDone={changed} /></Modal>}
      {modal === 'cash' && <Modal title={t('cash.snapshot.title')} onClose={() => setModal(null)}><SnapshotForm initial={snap} onDone={changed} /></Modal>}
    </section>
  )
}
