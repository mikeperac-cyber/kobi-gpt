import type { Lang as UiLang } from '../i18n/languages'

export type Lang = string // ISO 639-1 code of a buyer language: the market's, or 'en'
export type Template = 'industrial' | 'natural' | 'textile'
type S = string | null

export type ProductBlock = {
  product_id: string; name: S; short: S; long: S
  specs: { label: string; value: string }[]
  moq: S; packaging: S; photos: string[]
}
export type LocalizedContent = {
  hero: { headline: S; subheadline: S; cta: S }
  about: { story: S; city: S; founded_year: number | null; team_size: number | null; certifications: string[] }
  products: ProductBlock[]
  why_us: string[]
  export_info: { incoterms: string[]; lead_time: S; sample_policy: S }
  rfq: { title: S; intro: S }
  footer: { note: S }
  seo: { title: S; description: S }
}
export type SiteConfig = {
  local: LocalizedContent | null // the target market's language; null for English-language markets
  local_lang: string | null
  en: LocalizedContent; review: LocalizedContent
  review_language: UiLang // the producer's reading language
  slug_suggestion: string
  template: Template
  missing: string[]
  blockers?: string[] // pre-publish checklist (server-computed)
  positioning: 'b2b' | 'b2c'
}
export type Storefront = {
  _id?: string; slug: string; template: Template; status: 'draft' | 'published'
  site_config: SiteConfig
  country?: string // the market this page was made for
  market?: string | null // the company's market now
  needs_regen?: boolean // the market changed since: the page stays as it is until regenerated
  has_unpublished?: boolean // published, with saved changes buyers do not see until it is published again
}
