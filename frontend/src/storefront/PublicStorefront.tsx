import { useEffect, useState, type ReactNode } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api, ApiError } from '../api/client'
import RfqForm from './RfqForm'
import StorefrontView from './StorefrontView'
import { waLink } from './whatsapp'
import { str, type PublicCompany, type PublicLegal } from './strings'
import type { Lang, LocalizedContent } from './types'

export type PublicData = {
  slug: string; site_config: { local: LocalizedContent | null; local_lang: string | null; en: LocalizedContent; template: string }
  company: PublicCompany; legal: PublicLegal
}

type Early = { slug: string; res: Promise<Response> }

/** The page in the buyer's language: the market's by default, English on ?lang=en or when there is no local text. */
const content = (d: PublicData, lang: Lang): LocalizedContent => (lang === 'en' ? d.site_config.en : d.site_config.local ?? d.site_config.en)

/** Uses the request index.html started for this slug once; anything unusual goes through api() for its error handling. */
function loadPublic(slug: string): Promise<PublicData> {
  const w = window as unknown as { __sfEarly?: Early }
  const early = w.__sfEarly
  w.__sfEarly = undefined
  const viaApi = () => api<PublicData>(`/api/public/storefronts/${encodeURIComponent(slug)}`)
  if (!early || early.slug !== slug) return viaApi()
  return early.res.then((r) => (r.ok ? (r.json() as Promise<PublicData>) : viaApi()), viaApi)
}

export function usePublic() {
  const { slug = '' } = useParams()
  const [sp, setSp] = useSearchParams()
  const [data, setData] = useState<PublicData | null>(null)
  const local = data?.site_config.local ? data.site_config.local_lang : null
  const lang: Lang = sp.get('lang') === 'en' || !local ? 'en' : local
  const [err, setErr] = useState<'notFound' | 'loadError' | null>(null)
  useEffect(() => {
    let live = true
    loadPublic(slug)
      .then((d) => live && setData(d))
      .catch((e) => live && setErr(e instanceof ApiError && e.status === 404 ? 'notFound' : 'loadError'))
    return () => { live = false }
  }, [slug])
  useEffect(() => { document.documentElement.lang = lang }, [lang])
  return { slug, lang, local, data, err, setLang: (l: Lang) => setSp(l === 'en' ? { lang: 'en' } : {}, { replace: true }) }
}

export function LangSwitch({ lang, local, onChange }: { lang: Lang; local: string; onChange: (l: Lang) => void }) {
  return (
    <div className="flex justify-end gap-1 px-4 py-2 bg-white text-sm border-b border-slate-200" role="group" aria-label={str(lang).langLabel}>
      {[local, 'en'].map((l) => (
        <button key={l} onClick={() => onChange(l)} aria-pressed={lang === l}
          className={`min-h-9 px-3 rounded font-semibold ${lang === l ? 'bg-slate-900 text-white' : 'text-slate-700 hover:bg-slate-100'}`}>
          {l.toUpperCase()}
        </button>
      ))}
    </div>
  )
}

function setMeta(attr: 'name' | 'property', key: string, content: string) {
  let el = document.head.querySelector<HTMLMetaElement>(`meta[${attr}="${key}"]`)
  if (!el) { el = document.createElement('meta'); el.setAttribute(attr, key); document.head.appendChild(el) }
  el.content = content
}

function useHead(d: PublicData | null, lang: Lang, page?: string) {
  useEffect(() => {
    if (!d) return
    const c = content(d, lang)
    const title = [page, c.seo.title ?? d.company.name].filter(Boolean).join(' | ')
    document.title = title
    const desc = c.seo.description ?? c.hero.subheadline ?? ''
    const img = c.products.find((p) => p.photos[0])?.photos[0] ?? d.company.logo_url
    setMeta('name', 'description', desc)
    setMeta('property', 'og:title', title)
    setMeta('property', 'og:description', desc)
    if (img) setMeta('property', 'og:image', new URL(img, location.origin).href)
    if (d.company.logo_url) {
      let l = document.head.querySelector<HTMLLinkElement>('link[rel="icon"]')
      if (!l) { l = document.createElement('link'); l.rel = 'icon'; document.head.appendChild(l) }
      l.removeAttribute('type'); l.href = d.company.logo_url
    }
  }, [d, lang, page])
}

export function PublicShell({ children, page }: { children: (p: { data: PublicData; lang: Lang; slug: string }) => ReactNode; page?: string }) {
  const { slug, lang, local, data, err, setLang } = usePublic()
  useHead(data, lang, page)
  const s = str(lang)
  if (err) return <p className="p-8 text-center">{err === 'notFound' ? s.notFound : s.loadError}</p>
  if (!data) return <p className="p-8 text-center" role="status">{s.loading}</p>
  // English-only page (English-language market): nothing to switch
  return <>{local && <LangSwitch lang={lang} local={local} onChange={setLang} />}{children({ data, lang, slug })}</>
}

export default function PublicStorefront() {
  return (
    <PublicShell>
      {({ data, lang, slug }) => {
        const cfg = content(data, lang)
        const q = lang === 'en' ? '?lang=en' : ''
        const link = 'underline mr-4 inline-block py-2'
        return (
          <StorefrontView
            config={cfg} template={data.site_config.template} lang={lang} company={data.company}
            whatsapp={waLink(data.company.whatsapp, str(lang).waText.replace('{url}', location.href))}
            rfq={<RfqForm key={lang} slug={slug} lang={lang} productNames={cfg.products.map((p) => p.name).filter((n): n is string => !!n)} />}
            footer={<nav><Link className={link} to={`/s/${slug}/impressum${q}`}>{str(lang).imprint}</Link><Link className={link} to={`/s/${slug}/datenschutz${q}`}>{str(lang).privacy}</Link></nav>}
          />
        )
      }}
    </PublicShell>
  )
}
