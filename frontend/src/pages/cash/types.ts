import { ApiError } from '../../api/client'
import i18n from '../../i18n'
import { formatMoney } from '../../i18n/format'

export const CURRENCIES = ['TRY', 'EUR', 'USD'] as const
export const CATEGORIES = ['supplier', 'tax', 'sgk', 'loan', 'rent', 'energy', 'other'] as const
export type Amounts = Record<string, number>
export type Kind = 'receivable' | 'payable'

export interface Item {
  id: string; kind: Kind; counterparty: string; amount: number; currency: string; due_date: string
  issue_date: string | null; invoice_no: string | null; description: string; category: string | null
  payments: { date: string; amount: number }[]; remaining: number; status: 'open' | 'partly_paid' | 'paid' | 'cancelled'
  cancelled: boolean; source: string
}
export interface Recurring {
  id: string; name: string; category: string; amount: number; currency: string
  cadence: 'monthly' | 'quarterly' | 'yearly'; day_of_month: number; start_date: string; end_date: string | null
}
export interface Month {
  month: string; in: Amounts; out: Amounts; net: Amounts; balance: Amounts | null
  in_try: number | null; out_try: number | null; net_try: number | null; balance_try: number | null
}
export type SoonRow =
  | { kind: 'payable'; id: string; counterparty: string; due_date: string; remaining: number; currency: string; overdue: boolean }
  | { kind: 'recurring'; name: string; date: string; amount: number; currency: string; overdue: false }
export interface Forecast {
  months: Month[]
  short_cash: { month: string; amount_try: number | null; amounts: Amounts } | null
  overdue_receivables: { items: { id: string; counterparty: string; due_date: string; remaining: number; currency: string }[]; totals: Amounts }
  due_soon: { items: SoonRow[]; totals: Amounts }
  snapshot_stale: boolean
  rates: { date: string; EUR: { buy: number; sell: number }; USD: { buy: number; sell: number } } | null
  snapshot: { as_of: string; amounts: Amounts } | null
  possible: {
    deals: { lead_id: string; company_name: string; deal_value: number; deal_currency: string }[]
    quotes: { quote_id: string; lead_id: string; total: number; currency: string; valid_until: string }[]
  }
}

/** Message key for a failed call; the page translates it at render time. */
export const errKey = (x: unknown) => (x instanceof ApiError ? x.messageKey : 'errors.network')

/** Each currency as itself: "€1.000,00 + ₺500,00"; "—" when empty. */
export const fmtAmounts = (a: Amounts) => {
  const e = Object.entries(a)
  return e.length ? e.map(([c, v]) => formatMoney(v, c)).join(' + ') : '—'
}

/** Today's date in Turkey as YYYY-MM-DD (the server's tr_today), for date inputs. */
export const todayTr = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Istanbul' }).format(new Date())

/** "2027-01" -> "Ocak" / "January". */
export const monthName = (ym: string) => {
  const [y, m] = ym.split('-').map(Number)
  return new Intl.DateTimeFormat(i18n.language === 'en' ? 'en-GB' : 'tr-TR', { month: 'long' }).format(new Date(y, m - 1, 1))
}
