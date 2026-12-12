import { useTranslation } from 'react-i18next'
import { useAuth } from '../auth/AuthContext'
import { UI_LANGUAGES } from '../i18n/languages'

/** `onDark`: light colours for the teal menu and top bar. */
export default function LanguageSwitch({ onDark = false }: { onDark?: boolean }) {
  const { i18n, t } = useTranslation()
  const { setLanguage } = useAuth()
  return (
    <div role="group" aria-label={t('common.language')} className="flex items-center">
      {UI_LANGUAGES.map((l, i) => (
        <span key={l} className="flex items-center">
          {i > 0 && <span aria-hidden className={onDark ? 'text-[#8FB3B0]' : 'text-slate-400'}>|</span>}
          <button type="button" onClick={() => void setLanguage(l)} aria-pressed={i18n.language === l}
            className={`min-h-11 min-w-11 px-2 text-sm ${i18n.language === l ? 'font-bold underline underline-offset-4' : onDark ? '' : 'text-slate-600'} ${onDark ? `on-teal ${i18n.language === l ? 'text-white' : 'text-[#CFE3E1]'}` : ''}`}>
            {l.toUpperCase()}
          </button>
        </span>
      ))}
    </div>
  )
}
