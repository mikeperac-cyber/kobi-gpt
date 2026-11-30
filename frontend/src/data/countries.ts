// ISO-2 codes of common Turkish export markets; DE first because it is the default market.
export const EXPORT_COUNTRIES = [
  'DE', 'FR', 'IT', 'ES', 'NL', 'BE', 'AT', 'CH', 'GB', 'PL', 'RO', 'BG', 'GR', 'SE', 'DK',
  'AE', 'SA', 'QA', 'KW', 'IQ', 'IL', 'EG', 'MA', 'DZ', 'TN', 'NG', 'ZA',
  'US', 'CA', 'MX', 'BR', 'CL', 'AZ', 'GE', 'KZ', 'RU', 'UA', 'CN', 'JP', 'KR', 'IN', 'AU',
]

export function countryName(code: string, lang: string): string {
  try { return new Intl.DisplayNames([lang], { type: 'region' }).of(code) ?? code } catch { return code }
}
