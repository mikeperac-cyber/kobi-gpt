import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api/client'
import PhotoPicker from '../../components/PhotoPicker'
import Button from '../../components/ui/Button'
import Field from '../../components/ui/Field'
import Textarea from '../../components/ui/Textarea'

export interface CompanyGuess {
  name: string | null; city: string | null; sector: string | null; description_tr: string | null
  founded_year: number | null; employee_count: number | null; certifications: string[]; min_order_note: string | null
}
export interface ProductGuess { name_tr: string | null; description_tr: string | null; material_or_ingredients: string | null; unit: string | null }
export interface SetupDraft { company: CompanyGuess; product: ProductGuess }

const MIN = 10

/** First setup step: the producer says what they do in their own words; the app drafts the forms that follow. */
export default function StepTell({ text, photos, onText, onPhotos, onDraft, onSkip }: {
  text: string; photos: string[]; onText(v: string): void; onPhotos(v: string[]): void
  onDraft(d: SetupDraft | null): void; onSkip(): void
}) {
  const { t } = useTranslation()
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const go = async () => {
    if (text.trim().length < MIN) return setErr(t('onboarding.tell.tooShort'))
    setBusy(true); setErr('')
    try {
      const r = await api<{ draft: SetupDraft; source: string }>('/api/onboarding/draft', { method: 'POST', json: { text: text.trim(), photos } })
      onDraft(r.source === 'llm' ? r.draft : null)
    } catch { onDraft(null) } // no draft is not a dead end: the forms just start empty
    setBusy(false)
  }
  return (
    <section aria-labelledby="step-h">
      <h2 id="step-h" className="text-xl font-semibold">{t('onboarding.tell.title')}</h2>
      <p className="text-slate-600 mb-4">{t('onboarding.tell.intro')}</p>
      <Field label={t('onboarding.tell.label')} error={err}>
        <Textarea voice rows={5} maxLength={2000} value={text} placeholder={t('onboarding.tell.example')}
          onChange={(e) => { onText(e.target.value); setErr('') }} />
      </Field>
      <div className="mt-4">
        <p className="text-sm font-semibold">{t('onboarding.tell.photos')}</p>
        <p className="text-sm text-slate-600 mb-1">{t('onboarding.tell.photosHint')}</p>
        <PhotoPicker urls={photos} max={3} onChange={onPhotos} />
      </div>
      <div className="flex flex-wrap gap-3 mt-6">
        <Button type="button" className="flex-1" disabled={busy} onClick={() => void go()}>
          {busy ? t('onboarding.tell.working') : t('onboarding.tell.draft')}
        </Button>
        <Button type="button" variant="secondary" disabled={busy} onClick={onSkip}>{t('onboarding.tell.skip')}</Button>
      </div>
      {busy && <p role="status" className="text-sm text-slate-600 mt-2">{t('onboarding.tell.workingHint')}</p>}
    </section>
  )
}
