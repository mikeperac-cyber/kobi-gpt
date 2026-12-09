import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import Card from '../../components/ui/Card'
import { BuyersSample, GtipSample, StorefrontSample } from './HelperSamples'
import MarketsBand from './MarketsBand'

type Pair = { t: string; d: string }
const wrap = 'max-w-5xl mx-auto px-4 py-12'
const h2 = 'font-serif text-2xl font-semibold text-deep'
const HELPERS: [string, string, () => ReactNode][] = [
  ['storefront', 'helper-storefront', StorefrontSample],
  ['gtip', 'helper-gtip', GtipSample],
  ['buyers', 'helper-buyers', BuyersSample],
]
// question i links to the helper that answers it
const QUESTION_TARGET = ['helper-storefront', 'helper-gtip', 'helper-buyers', 'helper-gtip']

export default function LandingSections() {
  const { t } = useTranslation()
  const list = <T,>(k: string) => t(k, { returnObjects: true }) as T[]
  const products = list<string>('landing.products.items')
  const questions = list<{ q: string; a: string }>('landing.questions.items')
  const tools = list<Pair>('landing.tools.items')
  const steps = list<{ when: string; what: string }>('landing.week.steps')
  const trust = list<Pair>('landing.trust.items')
  return (
    <>
      <section className="bg-white border-b border-line">
        <div className="max-w-5xl mx-auto px-4 py-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink">
          <strong className="text-deep">{t('landing.products.lead')}</strong>
          <ul className="flex flex-wrap gap-x-2 gap-y-1">
            {products.map((p, i) => <li key={p}>{p}{i < products.length - 1 && <span aria-hidden> ·</span>}</li>)}
          </ul>
        </div>
      </section>

      <section>
        <div className={wrap}>
          <h2 className={h2}>{t('landing.questions.title')}</h2>
          <p className="mt-2 text-muted">{t('landing.questions.sub')}</p>
          <ul className="mt-6 grid gap-4 sm:grid-cols-2">
            {questions.map((q, i) => (
              <li key={q.q}>
                <a href={`#${QUESTION_TARGET[i]}`} className="block min-h-11 rounded-xl outline-deep focus-visible:outline-2 focus-visible:outline-offset-2">
                  <Card className="h-full flex items-start justify-between gap-3 hover:shadow-md">
                    <span>
                      <span className="block font-semibold text-ink">{q.q}</span>
                      <span className="mt-1 block text-sm text-muted">{q.a}</span>
                    </span>
                    <span aria-hidden className="text-sm font-semibold text-accent">{HELPERS.findIndex(([, id]) => id === QUESTION_TARGET[i]) + 1} ↓</span>
                  </Card>
                </a>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section id="helpers" className="bg-white scroll-mt-16">
        <div className={wrap}>
          <h2 className={h2}>{t('landing.helpers.title')}</h2>
          <p className="mt-2 text-muted">{t('landing.helpers.sub')}</p>
          <div className="mt-8 space-y-12">
            {HELPERS.map(([k, id, Sample], i) => (
              <div key={k} id={id} className="scroll-mt-16 grid gap-6 md:grid-cols-2 md:items-center">
                <div className={i % 2 ? 'md:order-2' : ''}>
                  <h3 className="font-serif text-xl font-semibold text-deep"><span className="text-accent">{i + 1}. </span>{t(`landing.helpers.${k}.title`)}</h3>
                  <p className="mt-2 text-ink">{t(`landing.helpers.${k}.text`)}</p>
                  <ul className="mt-3 list-disc pl-5 space-y-1 text-ink">
                    {list<string>(`landing.helpers.${k}.bullets`).map((b) => <li key={b}>{b}</li>)}
                  </ul>
                </div>
                <div><Sample /></div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <MarketsBand />

      <section>
        <div className={wrap}>
          <h2 className={h2}>{t('landing.tools.title')}</h2>
          <p className="mt-2 text-muted">{t('landing.tools.sub')}</p>
          <ul className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {tools.map((x) => <li key={x.t}><Card className="h-full"><h3 className="font-semibold text-ink">{x.t}</h3><p className="mt-1 text-sm text-muted">{x.d}</p></Card></li>)}
          </ul>
        </div>
      </section>

      <section className="bg-white">
        <div className={wrap}>
          <h2 className={h2}>{t('landing.week.title')}</h2>
          <ol className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {steps.map((s) => (
              <li key={s.when} className="border-l-4 border-accent pl-4">
                <h3 className="font-semibold text-deep">{s.when}</h3>
                <p className="mt-1 text-sm text-ink">{s.what}</p>
              </li>
            ))}
          </ol>
          <p className="mt-6 text-sm text-muted">{t('landing.week.caption')}</p>
        </div>
      </section>

      <section>
        <div className={wrap}>
          <h2 className={h2}>{t('landing.trust.title')}</h2>
          <ul className="mt-6 grid gap-4 md:grid-cols-3">
            {trust.map((x) => <li key={x.t}><Card className="h-full"><h3 className="font-semibold text-ink">{x.t}</h3><p className="mt-1 text-sm text-muted">{x.d}</p></Card></li>)}
          </ul>
        </div>
      </section>
    </>
  )
}
