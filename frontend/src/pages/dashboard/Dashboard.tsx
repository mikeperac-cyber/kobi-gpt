import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../../api/client'
import { useOnRfq } from '../../hooks/useRfqAlerts'
import Button from '../../components/ui/Button'
import Flag from '../../components/Flag'
import MarketGate from '../../components/MarketGate'
import Card from '../../components/ui/Card'
import Skeleton from '../../components/ui/Skeleton'
import ModuleCard from './ModuleCard'
import QrPresenter from '../../components/QrPresenter'
import ImpactPanel from './ImpactPanel'
import RoiPanel from './RoiPanel'
import StatsPanel from './StatsPanel'
import Notifications, { type Notif } from './Notifications'
import Roadmap, { type RoadmapState } from './Roadmap'
import CashWarning from '../cash/CashWarning'

type Data = {
  company: { name: string; country_code: string | null } // null: no target market yet
  storefront: { status: 'none' | 'draft' | 'published'; slug: string | null }
  compliance: { score: number | null }
  leads: { count: number; pending_approvals: number; followups_due: number; new_buyers?: { count: number } }
  roadmap: RoadmapState
  notifications: Notif[]
}

export default function Dashboard() {
  const { t } = useTranslation()
  const [data, setData] = useState<Data | null>(null)
  const [failed, setFailed] = useState(false)
  const load = useCallback(() => {
    setFailed(false)
    api<Data>('/api/dashboard').then(setData).catch(() => setFailed(true))
  }, [])
  useEffect(() => { load() }, [load])
  // background refresh: a failed request keeps what is on screen (and an open QR window)
  useOnRfq(useCallback(() => { api<Data>('/api/dashboard').then(setData).catch(() => {}) }, []))

  const markRead = (id: string) => {
    setData((d) => d && { ...d, notifications: d.notifications.map((n) => (n.id === id ? { ...n, read: true } : n)) })
    api(`/api/notifications/${id}/read`, { method: 'POST' }).catch(load)
  }

  if (failed) return (
    <Card role="alert" className="text-center space-y-3">
      <p>{t('dashboard.loadError')}</p>
      <Button onClick={load}>{t('dashboard.retry')}</Button>
    </Card>
  )
  if (!data) return (
    <div aria-busy="true" className="space-y-4">
      <Skeleton className="h-8 w-64" /><Skeleton className="h-24 w-full" />
      <div className="grid gap-4 sm:grid-cols-3"><Skeleton className="h-40" /><Skeleton className="h-40" /><Skeleton className="h-40" /></div>
    </div>
  )
  const { storefront: sf, compliance: c, leads: l } = data
  return (
    <section className="space-y-4">
      <header>
        <h1 className="text-2xl font-semibold">{t('dashboard.title')}</h1>
        <p className="text-slate-700">
          {data.company.name} {data.company.country_code && <Flag country={data.company.country_code} />}
        </p>
        <Link to="/command-center" className="inline-flex min-h-11 items-center underline text-deep font-semibold">{t('menu.commandCenterLink')}</Link>
      </header>
      {!data.company.country_code && <MarketGate>{(m) => <p className="text-slate-700"><Flag country={m} /></p>}</MarketGate>}
      <CashWarning />
      <Roadmap roadmap={data.roadmap} />
      <div className="grid gap-4 sm:grid-cols-3">
        <ModuleCard title={t('dashboard.storefront.title')} badge={t(`dashboard.storefront.${sf.status}`)} tone={sf.status === 'published' ? 'good' : 'neutral'}
          to="/storefront" cta={t(sf.status === 'none' ? 'dashboard.storefront.create' : 'dashboard.storefront.view')} />
        <ModuleCard title={t('dashboard.compliance.title')} badge={c.score == null ? t('dashboard.compliance.none') : t('dashboard.compliance.score', { score: c.score })}
          tone={c.score == null ? 'neutral' : 'good'} to="/compliance" cta={t('dashboard.compliance.run')} />
        <ModuleCard title={t('dashboard.leads.title')} badge={t('dashboard.leads.summary', { count: l.count, pending: l.pending_approvals })}
          note={[l.new_buyers?.count ? t('dashboard.leads.newBuyers', { count: l.new_buyers.count }) : '',
            l.followups_due > 0 ? t('dashboard.leads.followups', { count: l.followups_due }) : ''].filter(Boolean).join(' · ') || undefined}
          to={l.new_buyers?.count ? '/leads?find' : '/leads'} cta={t('dashboard.leads.find')} />
      </div>
      {sf.status === 'published' && <div className="flex justify-end"><QrPresenter /></div>}
      {sf.status === 'published' && <StatsPanel />}
      <RoiPanel />
      <ImpactPanel />
      <Notifications items={data.notifications} onRead={markRead} />
    </section>
  )
}
