import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import AgentSteps from '../../components/AgentSteps'
import Button from '../../components/ui/Button'
import Field from '../../components/ui/Field'
import Input from '../../components/ui/Input'
import Select from '../../components/ui/Select'
import Textarea from '../../components/ui/Textarea'
import { useJob } from '../../hooks/useJob'

const BUYER_TYPES = ['importer', 'distributor', 'wholesaler', 'retailer'] as const // what the backend accepts
const MAX = 5

interface Segment { name: string; countries: string[]; buyer_type: string; needs: string }
export interface Profile { brand_voice: string; icp: Segment[]; value_propositions: string[]; competitive_advantages: string[] }
interface FormSegment extends Omit<Segment, 'countries'> { countries: string }

const toForm = (p: Profile) => ({
  brand_voice: p.brand_voice, vp: [...p.value_propositions], adv: [...p.competitive_advantages],
  icp: p.icp.map((s) => ({ ...s, countries: s.countries.join(', '), buyer_type: (BUYER_TYPES as readonly string[]).includes(s.buyer_type) ? s.buyer_type : 'importer' })),
})

function Lines({ label, values, onChange, error, add, remove }: {
  label: string; values: string[]; onChange(v: string[]): void; error?: string; add: string; remove: string
}) {
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-semibold">{label}</legend>
      {values.map((v, i) => (
        <div key={i} className="flex gap-2">
          <Input value={v} maxLength={200} aria-label={`${label} ${i + 1}`} onChange={(e) => onChange(values.map((x, j) => (j === i ? e.target.value : x)))} />
          <Button type="button" variant="secondary" aria-label={`${remove}: ${label} ${i + 1}`} onClick={() => onChange(values.filter((_, j) => j !== i))}>✕</Button>
        </div>
      ))}
      {error && <p role="alert" className="text-brand font-semibold">{error}</p>}
      {values.length < MAX && <Button type="button" variant="secondary" onClick={() => onChange([...values, ''])}>+ {add}</Button>}
    </fieldset>
  )
}

export default function ProfileEditor({ initial }: { initial: Profile }) {
  const { t } = useTranslation()
  const [form, setForm] = useState(() => toForm(initial))
  const [jobId, setJobId] = useState<string | null>(null)
  const [drafted, setDrafted] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [fields, setFields] = useState<string[]>([])
  const [saved, setSaved] = useState(false)
  const [dirty, setDirty] = useState(false) // unsaved manual edits
  const { job, done } = useJob(jobId)
  const running = !!jobId && !done

  useEffect(() => {
    if (!done || job?.status !== 'done') return
    const d = (job.result as unknown as { draft: Profile } | null)?.draft
    if (d) { setForm(toForm(d)); setDrafted(true); setSaved(false); setDirty(false) }
  }, [done, job])

  const fail = (x: unknown) => setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network'))
  const bad = (prefix: string) => fields.some((f) => f === prefix || f.startsWith(`${prefix}.`))
  const msg = (prefix: string) => (bad(prefix) ? t('command.profile.fieldError') : undefined)
  const set = (patch: Partial<typeof form>) => { setForm((f) => ({ ...f, ...patch })); setSaved(false); setDirty(true) }
  const setSeg = (i: number, patch: Partial<FormSegment>) => set({ icp: form.icp.map((s, j) => (j === i ? { ...s, ...patch } : s)) })

  async function draft() {
    if (dirty && !window.confirm(t('command.profile.draftConfirm'))) return
    setErr(''); setBusy(true)
    try { setJobId((await api<{ job_id: string }>('/api/business/profile/draft', { method: 'POST' })).job_id) } catch (x) { fail(x) }
    setBusy(false)
  }

  async function save() {
    setErr(''); setFields([]); setSaved(false); setBusy(true)
    const lines = (a: string[]) => a.map((s) => s.trim()).filter(Boolean)
    try {
      await api('/api/business/profile', { method: 'PUT', json: {
        brand_voice: form.brand_voice.trim(), value_propositions: lines(form.vp), competitive_advantages: lines(form.adv),
        icp: form.icp.map((s) => ({ ...s, name: s.name.trim(), countries: s.countries.split(/[\s,;]+/).filter(Boolean) })),
      } })
      setSaved(true); setDrafted(false); setDirty(false)
    } catch (x) {
      if (x instanceof ApiError && x.status === 422 && x.fields.length) setFields(x.fields)
      fail(x)
    }
    setBusy(false)
  }

  return (
    <form onSubmit={(e) => { e.preventDefault(); void save() }} className="space-y-4">
      <p className="text-sm text-slate-700">{t('command.profile.intro')}</p>
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="secondary" disabled={busy || running} onClick={() => void draft()}>{t('command.profile.draft')}</Button>
      </div>
      {running && (
        <AgentSteps steps={job?.steps ?? [{ key: 'profile', status: 'waiting', elapsed_ms: null }]}
          labels={(k) => t(`command.profile.steps.${k}.label`)} explain={(k) => t(`command.profile.steps.${k}.explain`)} />
      )}
      {done && job?.status === 'error' && <p role="status" className="rounded-md bg-slate-100 p-4">{t('agent.failed')}</p>}
      {drafted && <p role="status" className="rounded-md bg-amber-50 border border-amber-300 p-3 font-semibold text-amber-900">{t('command.profile.draftNote')}</p>}

      <Field label={t('command.profile.brandVoice')} hint={t('command.profile.brandVoiceHint')} error={msg('brand_voice')}>
        <Textarea value={form.brand_voice} maxLength={600} onChange={(e) => set({ brand_voice: e.target.value })} />
      </Field>
      <Lines label={t('command.profile.valueProps')} values={form.vp} onChange={(vp) => set({ vp })} error={msg('value_propositions')}
        add={t('command.profile.add')} remove={t('command.profile.remove')} />
      <Lines label={t('command.profile.advantages')} values={form.adv} onChange={(adv) => set({ adv })} error={msg('competitive_advantages')}
        add={t('command.profile.add')} remove={t('command.profile.remove')} />

      <fieldset className="space-y-3">
        <legend className="text-sm font-semibold">{t('command.profile.icp')}</legend>
        {form.icp.map((s, i) => (
          <div key={i} className="rounded-md border border-slate-200 p-3 space-y-3">
            <div className="grid sm:grid-cols-3 gap-3">
              <Field label={t('command.profile.icpName')} error={msg(`icp.${i}.name`)}>
                <Input value={s.name} maxLength={120} onChange={(e) => setSeg(i, { name: e.target.value })} />
              </Field>
              <Field label={t('command.profile.icpCountries')} hint={t('command.profile.icpCountriesHint')} error={msg(`icp.${i}.countries`)}>
                <Input value={s.countries} onChange={(e) => setSeg(i, { countries: e.target.value })} />
              </Field>
              <Field label={t('command.profile.icpType')}>
                <Select value={s.buyer_type} onChange={(e) => setSeg(i, { buyer_type: e.target.value })}>
                  {BUYER_TYPES.map((b) => <option key={b} value={b}>{t(`leads.finder.types.${b}`)}</option>)}
                </Select>
              </Field>
            </div>
            <Field label={t('command.profile.icpNeeds')} error={msg(`icp.${i}.needs`)}>
              <Input value={s.needs} maxLength={500} onChange={(e) => setSeg(i, { needs: e.target.value })} />
            </Field>
            <Button type="button" variant="secondary" aria-label={`${t('command.profile.remove')}: ${s.name || i + 1}`} onClick={() => set({ icp: form.icp.filter((_, j) => j !== i) })}>{t('command.profile.remove')}</Button>
          </div>
        ))}
        {bad('icp') && !form.icp.some((_, i) => bad(`icp.${i}`)) && <p role="alert" className="text-brand font-semibold">{t('command.profile.fieldError')}</p>}
        {form.icp.length < MAX && (
          <Button type="button" variant="secondary" onClick={() => set({ icp: [...form.icp, { name: '', countries: '', buyer_type: 'importer', needs: '' }] })}>+ {t('command.profile.addIcp')}</Button>
        )}
      </fieldset>

      {err && <p role="alert" className="text-brand font-semibold">{err}</p>}
      {saved && <p role="status" className="font-semibold text-green-800">{t('command.profile.saved')}</p>}
      <Button type="submit" disabled={busy || running}>{t('common.save')}</Button>
    </form>
  )
}
