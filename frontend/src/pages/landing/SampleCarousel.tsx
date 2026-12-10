import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { countryName } from '../../data/countries'
import { SAMPLES } from './samples'
import SampleIcon from './SampleIcon'

export default function SampleCarousel() {
  const { t, i18n } = useTranslation()
  const [i, setI] = useState(0)
  const [hovered, setHovered] = useState(false)
  const [focused, setFocused] = useState(false)
  const [stopped, setStopped] = useState(false)
  const paused = hovered || focused || stopped
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  useEffect(() => {
    if (paused || reduced) return
    const id = setInterval(() => setI((n) => (n + 1) % SAMPLES.length), 6000)
    return () => clearInterval(id)
  }, [paused, reduced])
  const s = SAMPLES[i]
  return (
    <div
      role="group"
      aria-roledescription="carousel"
      aria-label={t('landing.carousel.name')}
      onPointerEnter={() => setHovered(true)}
      onPointerLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setFocused(false) }}
    >
      <div className="rounded-xl bg-white p-4 text-ink shadow-lg">
        <p className="min-h-8 text-xs font-semibold tracking-wide text-muted sm:min-h-0">{t('landing.carousel.label', { country: countryName(s.country, i18n.language) })}</p>
        <div lang={s.buyerLang}>
          <p className="mt-2 min-h-14 font-serif text-lg font-semibold sm:min-h-0">{t(`landing.samples.${s.id}.headline`)}</p>
        <div className="mt-3 h-32 rounded-lg flex items-center justify-center" style={{ background: s.gradient }}><SampleIcon id={s.id} /></div>
        <p className="mt-3 min-h-10 text-sm">{t(`landing.samples.${s.id}.body`)}</p>
        <p className="mt-1 text-xs font-semibold text-muted">{t(`landing.samples.${s.id}.facts`)}</p>
        <span className="mt-4 inline-block rounded-md bg-accent px-3 py-1.5 text-sm font-semibold text-white">{t(`landing.samples.pill.${s.buyerLang}`)}</span>
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {SAMPLES.map((x, n) => (
          <button
            key={x.id}
            type="button"
            aria-pressed={n === i}
            onClick={() => setI(n)}
            className={`min-h-11 rounded-full px-3 text-sm outline-white on-teal ${n === i ? 'bg-white font-semibold text-deep' : 'border border-white/30 text-[#CFE3E1] hover:border-white'}`}
          >
            {t(`landing.samples.${x.id}.pair`)}
          </button>
        ))}
        {!reduced && (
          <button
            type="button"
            onClick={() => setStopped((v) => !v)}
            className="ml-2 min-h-11 px-3 text-sm font-semibold text-[#CFE3E1] outline-white on-teal"
          >
            <span aria-hidden="true">{stopped ? '▶ ' : '❚❚ '}</span>{t(stopped ? 'landing.carousel.play' : 'landing.carousel.pause')}
          </button>
        )}
      </div>
    </div>
  )
}
