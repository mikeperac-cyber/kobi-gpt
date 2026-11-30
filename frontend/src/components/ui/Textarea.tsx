import { useRef, type TextareaHTMLAttributes } from 'react'
import { useTranslation } from 'react-i18next'
import { useSpeech } from '../../hooks/useSpeech'

type Props = TextareaHTMLAttributes<HTMLTextAreaElement> & {
  /** Show a dictation button (UI language). Only for fields the producer writes in Turkish/English themselves. */
  voice?: boolean
}

const setNative = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value')!.set!

export default function Textarea({ className = '', voice = false, ...p }: Props) {
  const { t, i18n } = useTranslation()
  const ref = useRef<HTMLTextAreaElement>(null)
  const speech = useSpeech(i18n.language === 'en' ? 'en-US' : 'tr-TR', (s) => {
    const el = ref.current
    if (!el) return
    const next = (el.value ? `${el.value} ${s}` : s).slice(0, p.maxLength ?? undefined)
    // Controlled inputs ignore el.value = x; the native setter + input event goes through React's onChange.
    setNative.call(el, next)
    el.dispatchEvent(new Event('input', { bubbles: true }))
  })
  const area = <textarea ref={ref} rows={4} {...p} className={`w-full px-3 py-2 rounded-md border border-slate-300 bg-white focus:outline-2 focus:outline-navy ${className}`} />
  if (!voice || !speech.supported || p.disabled || p.readOnly) return area
  return (
    <div>
      {area}
      <div className="mt-1 flex flex-wrap items-center gap-2">
        <button type="button" onClick={speech.listening ? speech.stop : speech.start} aria-pressed={speech.listening}
          className="min-h-11 px-3 rounded-md border border-slate-300 bg-white text-sm font-semibold text-navy focus-visible:outline-2 focus-visible:outline-navy">
          {speech.listening ? `■ ${t('storefront.micStop')}` : `🎤 ${t('storefront.mic')}`}
        </button>
        {speech.listening && <span className="text-sm text-slate-600" role="status">{t('storefront.listening')} {speech.transcript}</span>}
      </div>
    </div>
  )
}
