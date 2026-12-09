import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router-dom'

type Section = { title: string; body: string }

function Doc({ id, k }: { id: string; k: 'terms' | 'refund' }) {
  const { t } = useTranslation()
  const sections = t(`${k}.sections`, { returnObjects: true }) as Section[]
  return (
    <article id={id} aria-labelledby={`${id}-h`} className="space-y-3 text-sm leading-relaxed">
      <h1 id={`${id}-h`} className="text-2xl font-semibold">{t(`${k}.title`)}</h1>
      <p className="text-muted">{t('legal.updated', { date: '10.12.2026' })}</p>
      <p>{t(`${k}.intro`)}</p>
      {sections.map((s, i) => (
        <section key={i}>
          <h2 className="font-semibold text-base">{i + 1}. {s.title}</h2>
          <p>{s.body}</p>
        </section>
      ))}
    </article>
  )
}

/** Terms of service and refund policy. Drafts: operator details in [brackets] and a legal review are pending. */
export default function Terms() {
  const { t } = useTranslation()
  const { hash } = useLocation()
  useEffect(() => { if (hash) document.getElementById(hash.slice(1))?.scrollIntoView() }, [hash])
  return (
    <div className="space-y-10 max-w-3xl">
      <Doc id="kosullar" k="terms" />
      <Doc id="iade" k="refund" />
      <p className="text-sm text-muted">{t('legal.placeholderNote')} <Link to="/privacy" className="underline">{t('legal.privacyLink')}</Link></p>
    </div>
  )
}
