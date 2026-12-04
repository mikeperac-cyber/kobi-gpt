import { useEffect, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import Skeleton from '../../components/ui/Skeleton'
import CrmFunnel, { type CrmData } from './CrmFunnel'
import LedgerTable, { type LedgerData } from './LedgerTable'
import ProfileEditor, { type Profile } from './ProfileEditor'
import PulseCard, { type PulseData } from './PulseCard'

/** One independent fetch: a failure stays inside its own section, with a retry. */
function useLoad<T>(path: string) {
  const [s, setS] = useState<{ data?: T; err?: string }>({})
  const [n, setN] = useState(0)
  // err is a message key, translated at render: a language switch must not re-run the load or remount sections
  useEffect(() => {
    let off = false
    api<T>(path)
      .then((data) => !off && setS({ data }))
      .catch((x) => !off && setS({ err: x instanceof ApiError ? x.messageKey : 'errors.network' }))
    return () => { off = true }
  }, [path, n])
  return { ...s, reload: () => setN((v) => v + 1) }
}

function Section<T>({ title, load, children }: { title: string; load: { data?: T; err?: string; reload(): void }; children(d: T): ReactNode }) {
  const { t } = useTranslation()
  return (
    <Card className="space-y-3">
      <h2 className="text-lg font-semibold">{title}</h2>
      {load.err ? (
        <div className="space-y-2">
          <p role="alert" className="text-brand font-semibold">{t(load.err)}</p>
          <Button variant="secondary" onClick={load.reload}>{t('common.retry')}</Button>
        </div>
      ) : load.data === undefined ? (
        <div role="status"><span className="sr-only">{t('common.loading')}</span><Skeleton className="h-20" /></div>
      ) : children(load.data)}
    </Card>
  )
}

export default function CommandCenter() {
  const { t } = useTranslation()
  const pulse = useLoad<PulseData>('/api/business/pulse')
  const crm = useLoad<CrmData>('/api/business/crm')
  const ledger = useLoad<LedgerData>('/api/business/ledger')
  const profile = useLoad<Profile>('/api/business/profile')
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">{t('command.title')}</h1>
      <Section title={t('command.pulse.title')} load={pulse}>{(d) => <PulseCard data={d} />}</Section>
      <Section title={t('command.crm.title')} load={crm}>{(d) => <CrmFunnel data={d} />}</Section>
      <Section title={t('command.ledger.title')} load={ledger}>{(d) => <LedgerTable data={d} />}</Section>
      <Section title={t('command.profile.title')} load={profile}>{(d) => <ProfileEditor initial={d} />}</Section>
    </div>
  )
}
