export type Sample = { id: string; product: string; country: string; buyerLang: 'en' | 'de'; gradient: string }

export const SAMPLES: Sample[] = [
  { id: 'towels', product: 'towels', country: 'US', buyerLang: 'en', gradient: 'linear-gradient(135deg,#E8D9C4,#B9A58A)' },
  { id: 'olive-oil', product: 'olive-oil', country: 'JP', buyerLang: 'en', gradient: 'linear-gradient(135deg,#C9D49A,#7A8B3C)' },
  { id: 'fasteners', product: 'fasteners', country: 'DE', buyerLang: 'de', gradient: 'linear-gradient(135deg,#C5CCD3,#7C8893)' },
  { id: 'furniture', product: 'furniture', country: 'AE', buyerLang: 'en', gradient: 'linear-gradient(135deg,#D9B38C,#8F5E3B)' },
]
