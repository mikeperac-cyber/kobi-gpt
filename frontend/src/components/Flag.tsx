import { useTranslation } from 'react-i18next'
import { countryName } from '../data/countries'

/** A country's name in the UI language (any country; no per-country drawings). */
export default function Flag({ country }: { country: string }) {
  const { i18n } = useTranslation()
  return <span>{countryName(country, i18n.language)}</span>
}
