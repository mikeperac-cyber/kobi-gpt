import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import AgentSteps from '../../components/AgentSteps'
import MarketGate from '../../components/MarketGate'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import Field from '../../components/ui/Field'
import Input from '../../components/ui/Input'
import Select from '../../components/ui/Select'
import Textarea from '../../components/ui/Textarea'
import { countryName, EXPORT_COUNTRIES } from '../../data/countries'
import { formatDate } from '../../i18n/format'
import { useJob } from '../../hooks/useJob'

const CTAS = ['quote', 'catalog', 'sample', 'visit'] as const
const FORMATS = ['square', 'story', 'landscape'] as const
const STEPS = ['facts', 'copy']
type Variant = { headline: string; body: string; body_tr: string; cta: (typeof CTAS)[number]; hashtags: string[] }
export type Ad = { id: string; product_id: string; country: string; language: string; source: string; created_at: string; audience_note: string; variants: Variant[] }

function VariantCard({ ad, index, onSaved }: { ad: Ad; index: number; onSaved(ad: Ad): void }) {
  const { t } = useTranslation()
  const [v, setV] = useState(ad.variants[index])
  const [tags, setTags] = useState(v.hashtags.join(', '))
  const [fmt, setFmt] = useState<(typeof FORMATS)[number]>('square')
  const [rev, setRev] = useState(0)
  const [msg, setMsg] = useState('')
  const src = `/api/ads/${ad.id}/image?variant=${index}&format=${fmt}`
  const save = async () => {
    setMsg('')
    const mine = { ...v, hashtags: tags.split(/[,\s]+/).filter(Boolean) }
    try {
      const saved = await api<Ad>(`/api/ads/${ad.id}`, { method: 'PATCH', json: { variants: ad.variants.map((x, i) => (i === index ? mine : x)) } })
      onSaved(saved); setRev((r) => r + 1); setMsg(t('ads.saved'))
    } catch (x) { setMsg(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
  }
  return (
    <article className="rounded-lg border border-line bg-white p-4 grid gap-4 md:grid-cols-[1fr_minmax(0,320px)]">
      <div className="space-y-3">
        <h2 className="font-semibold">{t('ads.variant', { n: index + 1 })}</h2>
        <Field label={t('ads.headline')}><Input value={v.headline} maxLength={40} onChange={(e) => setV({ ...v, headline: e.target.value })} /></Field>
        <Field label={t('ads.body')} hint={t('ads.bodyTr', { text: v.body_tr })}>
          <Textarea value={v.body} maxLength={150} rows={3} onChange={(e) => setV({ ...v, body: e.target.value })} />
        </Field>
        <Field label={t('ads.cta')}>
          <Select value={v.cta} onChange={(e) => setV({ ...v, cta: e.target.value as Variant['cta'] })}>
            {CTAS.map((c) => <option key={c} value={c}>{t(`ads.ctas.${c}`)}</option>)}
          </Select>
        </Field>
        <Field label={t('ads.hashtags')}><Input value={tags} onChange={(e) => setTags(e.target.value)} /></Field>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="button" variant="secondary" onClick={() => void save()}>{t('ads.save')}</Button>
          {msg && <p role="status" className="text-sm">{msg}</p>}
        </div>
      </div>
      <div className="space-y-2">
        <fieldset className="flex flex-wrap gap-3 text-sm">
          <legend className="sr-only">{t('ads.format')}</legend>
          {FORMATS.map((f) => (
            <label key={f} className="flex items-center gap-1 min-h-11">
              <input type="radio" name={`fmt-${ad.id}-${index}`} className="w-5 h-5" checked={fmt === f} onChange={() => setFmt(f)} />
              {t(`ads.formats.${f}`)}
            </label>
          ))}
        </fieldset>
        <img src={`${src}&v=${rev}`} alt={t('ads.preview', { n: index + 1 })} className="w-full rounded border border-line" />
        <a href={src} download className="inline-flex min-h-11 items-center underline font-semibold">{t('ads.download')}</a>
      </div>
    </article>
  )
}

function AdStudio({ market }: { market: string }) {
  const { t, i18n } = useTranslation()
  const [products, setProducts] = useState<{ id: string; name_tr: string }[]>([])
  const [ads, setAds] = useState<Ad[]>([])
  const [product, setProduct] = useState('')
  const [country, setCountry] = useState(market)
  const [current, setCurrent] = useState<Ad | null>(null)
  const [jobId, setJobId] = useState<string | null>(null)
  const [err, setErr] = useState('')
  const { job, done } = useJob(jobId)

  useEffect(() => {
    api<{ id: string; name_tr: string }[]>('/api/products').then((p) => { setProducts(p); setProduct((c) => c || p[0]?.id || '') }).catch(() => undefined)
    api<Ad[]>('/api/ads').then(setAds).catch(() => undefined)
  }, [])
  const fresh = done ? (job?.result as { ad?: Ad } | null | undefined)?.ad ?? null : null
  const shown = current ?? fresh // a picked or edited ad wins over the job's result
  // saved edits live in `ads`, so they win over the job's original copy of the same ad
  const list = fresh && !ads.some((x) => x.id === fresh.id) ? [fresh, ...ads] : ads
  const running = !!jobId && !done
  const failed = done && job?.status === 'error'
  const saved = (ad: Ad) => { setCurrent(ad); setAds((a) => [ad, ...a.filter((x) => x.id !== ad.id)]) }

  const start = async () => {
    setErr(''); setCurrent(null)
    if (fresh && !ads.some((x) => x.id === fresh.id)) setAds([fresh, ...ads]) // keep the last result in the list
    try { setJobId((await api<{ job_id: string }>('/api/ads', { method: 'POST', json: { product_id: product, country } })).job_id) }
    catch (x) { setErr(x instanceof ApiError ? t(x.messageKey) : t('errors.network')) }
  }
  const name = (id: string) => products.find((p) => p.id === id)?.name_tr ?? ''

  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">{t('ads.title')}</h1>
      <p className="text-sm text-muted">{t('ads.intro')}</p>
      <Card>
        <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] items-end">
          <Field label={t('ads.product')}>
            <Select value={product} onChange={(e) => setProduct(e.target.value)}>
              {products.map((p) => <option key={p.id} value={p.id}>{p.name_tr}</option>)}
            </Select>
          </Field>
          <Field label={t('ads.country')}>
            <Select value={country} onChange={(e) => setCountry(e.target.value)}>
              {EXPORT_COUNTRIES.map((c) => <option key={c} value={c}>{countryName(c, i18n.language)}</option>)}
            </Select>
          </Field>
          <Button type="button" disabled={!product || running} onClick={() => void start()}>{t('ads.prepare')}</Button>
        </div>
        {err && <p role="alert" className="mt-2 text-brand font-semibold">{err}</p>}
        {failed && <p role="status" className="mt-2 rounded-md bg-slate-100 p-3">{t('agent.failed')}</p>}
      </Card>

      {running && (
        <AgentSteps steps={job?.steps ?? STEPS.map((key) => ({ key, status: 'waiting' as const, elapsed_ms: null }))}
          labels={(k) => t(`ads.steps.${k}.label`)} explain={(k) => t(`ads.steps.${k}.explain`)} />
      )}

      {shown && (
        <div className="space-y-3">
          <p className="rounded-lg border border-line bg-cream px-3 py-2 text-sm">{t('ads.youPost')}</p>
          {shown.source === 'template' && <p role="status" className="text-sm">{t('ads.template')}</p>}
          {shown.audience_note && <p className="text-sm"><span className="font-semibold">{t('ads.audience')}: </span>{shown.audience_note}</p>}
          {shown.variants.map((_, i) => <VariantCard key={`${shown.id}-${i}`} ad={shown} index={i} onSaved={saved} />)}
        </div>
      )}

      {list.length > 0 && (
        <Card>
          <h2 className="text-lg font-semibold mb-2">{t('ads.earlier')}</h2>
          <ul className="space-y-1">
            {list.map((a) => (
              <li key={a.id}>
                <button type="button" className="underline min-h-11 text-left" onClick={() => setCurrent(a)}>
                  {name(a.product_id) || t('ads.product')} · {countryName(a.country, i18n.language)} · {formatDate(a.created_at)}
                </button>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </section>
  )
}

/** Ads are written in a market's language: choose the target market first. */
export default function AdsPage() {
  return <MarketGate>{(market) => <AdStudio market={market} />}</MarketGate>
}
