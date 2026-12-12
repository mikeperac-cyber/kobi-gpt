import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { companyPayload, emptyCompany, serverErrs, type CompanyDraft } from '../../components/CompanyFields'
import { emptyProduct, productPayload, type ProductDraft } from '../../components/ProductForm'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import StepCompany from './StepCompany'
import StepMarket from './StepMarket'
import StepProduct from './StepProduct'
import StepTell, { type SetupDraft } from './StepTell'

const TOTAL = 4
const str = (v: string | number | null | undefined) => (v == null ? '' : String(v))

export default function Wizard() {
  const { t } = useTranslation()
  const { user, refresh } = useAuth()
  const nav = useNavigate()
  const [step, setStep] = useState(0)
  const [company, setCompany] = useState<CompanyDraft>(() => ({ ...emptyCompany, email: user?.email ?? '' }))
  const [product, setProduct] = useState<ProductDraft>(emptyProduct)
  const [market, setMarket] = useState('') // '' = Sonra seçeceğim
  const [tell, setTell] = useState('')
  const [tellPhotos, setTellPhotos] = useState<string[]>([])
  const [drafted, setDrafted] = useState<'yes' | 'failed' | ''>('')
  const [cErrs, setCErrs] = useState<Record<string, string>>({})
  const [pErrs, setPErrs] = useState<Record<string, string>>({})
  const [top, setTop] = useState('')
  const [busy, setBusy] = useState(false)
  if (user?.has_company && !busy) return <Navigate to="/" replace />

  const go = (n: number) => { setStep(n); setTop(''); window.scrollTo(0, 0) }
  // the AI's guess only fills what the producer has not typed yet; every field stays editable on the next steps
  const applyDraft = (d: SetupDraft | null) => {
    setProduct((p) => ({ ...p, photos: p.photos.length ? p.photos : tellPhotos,
      ...(d && { name_tr: p.name_tr || str(d.product.name_tr), description_tr: p.description_tr || str(d.product.description_tr),
        material_or_ingredients: p.material_or_ingredients || str(d.product.material_or_ingredients), unit: d.product.unit ?? p.unit }) }))
    if (d) {
      const c = d.company
      setCompany((x) => ({ ...x, name: x.name || str(c.name), city: x.city || str(c.city), sector: x.sector || str(c.sector),
        description_tr: x.description_tr || str(c.description_tr), founded_year: x.founded_year || str(c.founded_year),
        employee_count: x.employee_count || str(c.employee_count), min_order_note: x.min_order_note || str(c.min_order_note),
        certifications: x.certifications.length ? x.certifications : c.certifications }))
    }
    setDrafted(d ? 'yes' : 'failed')
    go(1)
  }
  const next = () => {
    if (step === 1) {
      const { errs } = companyPayload(company)
      setCErrs(errs)
      if (!Object.keys(errs).length) go(2)
    } else {
      const { errs } = productPayload(product, 'onboarding')
      setPErrs(errs)
      if (!Object.keys(errs).length) go(3)
    }
  }
  const submit = async () => {
    const c = companyPayload(company)
    const p = productPayload(product, 'onboarding')
    if (Object.keys(c.errs).length) { setCErrs(c.errs); return go(1) }
    if (Object.keys(p.errs).length) { setPErrs(p.errs); return go(2) }
    setBusy(true)
    setTop('')
    try {
      await api('/api/onboarding', { method: 'POST', json: { company: c.payload, product: p.payload, market: { country_code: market || null } } })
      await refresh()
      nav('/', { replace: true })
    } catch (x) {
      setBusy(false)
      if (x instanceof ApiError && x.code === 'company_exists') { await refresh(); return nav('/', { replace: true }) }
      const ce = serverErrs(x, 'company.'), pe = serverErrs(x, 'product.')
      setCErrs(ce.fields)
      setPErrs(pe.fields)
      if (Object.keys(ce.fields).length) return go(1)
      if (Object.keys(pe.fields).length) return go(2)
      setTop(ce.top || pe.top || 'errors.generic')
    }
  }

  return (
    <Card className="max-w-2xl mx-auto">
      <h1 className="text-2xl font-semibold">{t('onboarding.title')}</h1>
      <p className="text-sm font-semibold mt-2" aria-live="polite">{t('onboarding.stepOf', { n: step + 1, total: TOTAL })}</p>
      <div className="h-2 bg-slate-200 rounded-full mt-1 mb-5" role="progressbar" aria-valuemin={1} aria-valuemax={TOTAL} aria-valuenow={step + 1}>
        <div className="h-2 bg-accent rounded-full transition-all" style={{ width: `${((step + 1) / TOTAL) * 100}%` }} />
      </div>
      {(step === 1 || step === 2) && drafted && (
        <p role="status" className="mb-4 rounded-lg border border-line bg-cream px-3 py-2 text-sm">
          {t(drafted === 'yes' ? 'onboarding.tell.check' : 'onboarding.tell.failed')}
        </p>
      )}
      {step === 0 && <StepTell text={tell} photos={tellPhotos} onText={setTell} onPhotos={setTellPhotos} onDraft={applyDraft}
        onSkip={() => { setProduct((p) => ({ ...p, photos: p.photos.length ? p.photos : tellPhotos })); go(1) }} />}
      {step === 1 && <StepCompany value={company} onChange={(v) => { setCompany(v); setCErrs({}) }} errs={cErrs} />}
      {step === 2 && <StepProduct value={product} onChange={(v) => { setProduct(v); setPErrs({}) }} errs={pErrs} />}
      {step === 3 && <StepMarket value={market} onChange={setMarket} />}
      {top && <p role="alert" className="text-brand font-semibold mt-4">{t(top)}</p>}
      {step > 0 && <div className="flex gap-3 mt-6">
        {step > 0 && <Button type="button" variant="secondary" disabled={busy} onClick={() => go(step - 1)}>{t('onboarding.back')}</Button>}
        {step < 3
          ? <Button type="button" className="flex-1" onClick={next}>{t('onboarding.next')}</Button>
          : <Button type="button" className="flex-1" disabled={busy} onClick={() => void submit()}>{busy ? t('onboarding.creating') : t('onboarding.finish')}</Button>}
      </div>}
    </Card>
  )
}
