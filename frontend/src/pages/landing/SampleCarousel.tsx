import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { countryName } from '../../data/countries'
import { SAMPLES } from './samples'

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
        <div className="mt-3 h-32 rounded-lg" style={{ background: s.gradient }} />
        <div className="mt-3 h-2 w-4/5 rounded bg-line" />
        <div className="mt-2 h-2 w-3/5 rounded bg-line" />
        <span className="mt-4 inline-block rounded-md bg-accent px-3 py-1.5 text-sm font-semibold text-white">{t(`landing.samples.pill.${s.buyerLang}`)}</span>
        </div>
      </div>
      <p className="mt-3 text-sm text-[#CFE3E1]">{SAMPLES.map((x) => t(`landing.samples.${x.id}.pair`)).join(' · ')}</p>
      <div className="mt-1 flex">
        {SAMPLES.map((x, n) => (
          <button
            key={x.id}
            type="button"
            aria-label={t('landing.carousel.show', { n: n + 1, total: SAMPLES.length })}
            aria-pressed={n === i}
            onClick={() => setI(n)}
            className="min-h-11 min-w-11 inline-flex items-center justify-center outline-white on-teal"
          >
            <span className={`h-2.5 w-2.5 rounded-full ${n === i ? 'bg-white' : 'bg-white/40'}`} />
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
