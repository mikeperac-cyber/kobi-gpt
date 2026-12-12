import { Component, type ReactNode } from 'react'
import { str } from './strings'

// Wraps the whole app: no producer i18n and no page data here, so the copy is English.
export default class PublicBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  componentDidCatch(e: Error) { console.error(e) }
  render() {
    if (!this.state.failed) return this.props.children
    const lang = 'en'
    const s = str(lang)
    return (
      <div role="alert" lang={lang} className="min-h-screen flex flex-col items-center justify-center gap-3 p-6 text-center">
        <h1 className="text-xl font-semibold">{s.errTitle}</h1>
        <p>{s.errBody}</p>
        <button onClick={() => location.reload()} className="rounded-md px-5 py-3 min-h-11 font-semibold bg-slate-900 text-white">{s.retry}</button>
      </div>
    )
  }
}
