export type Check = { code: string; ok: boolean; field: string | null }
export type FieldValue = string | number | null
export type Contract = {
  id: string; lead_id: string; quote_id: string | null; kind: 'sales_contract' | 'nda'; status: 'draft' | 'final'; source: string
  langs: string[]; fields: Record<string, FieldValue>; checks: Check[]; template_reviewed: boolean; notes?: string
  created_at: string; final_at: string | null
}
export const CHOICES: Record<string, string[]> = {
  payment_terms: ['cash_advance', 'advance_30_70', 'lc', 'cad'], governing_law: ['tr', 'cisg_tr'], forum: ['istac', 'icc', 'courts_tr'],
  incoterm: ['EXW', 'FCA', 'FOB', 'CIF', 'DAP'],
}
export const NUMERIC = new Set(['quantity', 'unit_price', 'freight', 'total', 'delivery_weeks', 'term_years'])
