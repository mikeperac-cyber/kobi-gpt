// ISO-2 codes of common Turkish export markets, alphabetical. No default: a company picks one or none.
// Keep in step with backend/app/core/markets.py MARKETS (tests/test_markets.py checks).
export const EXPORT_COUNTRIES = [
  'AE', 'AT', 'AU', 'AZ', 'BE', 'BG', 'BR', 'CA', 'CH', 'CL', 'CN', 'DE', 'DK', 'DZ',
  'EG', 'ES', 'FR', 'GB', 'GE', 'GR', 'IL', 'IN', 'IQ', 'IT', 'JP', 'KR', 'KW', 'KZ',
  'MA', 'MX', 'NG', 'NL', 'PL', 'QA', 'RO', 'RU', 'SA', 'SE', 'TN', 'UA', 'US', 'ZA',
]

export function countryName(code: string, lang: string): string {
  try { return new Intl.DisplayNames([lang], { type: 'region' }).of(code) ?? code } catch { return code }
}

/** EXPORT_COUNTRIES sorted by their name in `lang`, for country pickers. */
export function countriesByName(lang: string): string[] {
  return [...EXPORT_COUNTRIES].sort((a, b) => countryName(a, lang).localeCompare(countryName(b, lang), lang))
}
