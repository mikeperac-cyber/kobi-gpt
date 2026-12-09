import { useEffect } from 'react'
import { BrowserRouter } from 'react-router-dom'
import '@fontsource/noto-serif/latin-600.css'
import '@fontsource/noto-serif/latin-ext-600.css'
import './i18n'
import App from './App'
import { AuthProvider } from './auth/AuthContext'
import { DemoGuideProvider } from './components/DemoGuide'
import ErrorBoundary from './components/ErrorBoundary'

export default function ProducerApp() {
  useEffect(() => {
    const meta = document.querySelector('meta[name="theme-color"]')
    const prev = meta?.getAttribute('content') ?? null
    meta?.setAttribute('content', '#0F3D3E')
    return () => { if (prev !== null) meta?.setAttribute('content', prev) }
  }, [])
  return (
    <div className="producer min-h-screen">
      <ErrorBoundary>
        <BrowserRouter>
          <AuthProvider>
            <DemoGuideProvider><App /></DemoGuideProvider>
          </AuthProvider>
        </BrowserRouter>
      </ErrorBoundary>
    </div>
  )
}
