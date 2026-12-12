export type FollowupDue = { step: 1 | 2; since: string; message_id: string }

export interface Lead {
  id: string
  company_name: string
  country: string
  contact_name?: string
  email?: string
  email_bounced?: string
  phone?: string
  website?: string | null
  notes?: string
  source: 'rfq' | 'csv_import' | 'manual' | 'demo' | 'web_search'
  source_note: string
  status: string
  stage?: 'lead' | 'negotiating' | 'active' | 'loyal' | 'closed'
  loyal?: boolean
  score: number
  score_breakdown?: Record<string, number>
  is_hot: boolean
  is_demo: boolean
  products_of_interest?: string[]
  quantity?: string | number | null
  created_at: string
  deal_value?: number | null // self-reported when the lead was marked won
  deal_currency?: 'EUR' | 'USD' | 'TRY' | null
  won_at?: string | null
  buyer_type?: string | null
  evidence?: string | null
  verified?: boolean
  source_url?: string | null
  pitch_pdf_url?: string | null
  pitch_product_id?: string | null
  pitch_fallback?: boolean
  followup_due?: FollowupDue | null // set while a follow-up email is due (no reply yet)
}

export interface Analysis {
  translation: string | null
  summary: string[]
  intent: string
  terms: { quantity: string | null; incoterm: string | null; delivery_date: string | null; certifications: string[] }
  red_flags: string[]
  opt_out: boolean
  opt_out_source?: string
}

export interface Message {
  id: string
  lead_id: string
  direction: 'inbound' | 'outbound'
  kind: string
  language: string
  subject: string | null
  body: string
  body_tr: string | null
  translation_language?: string
  translation_fallback?: boolean
  fallback?: boolean
  status: string
  delivery_channel?: string | null
  producer_confirmed_at?: string | null
  created_at: string
  analysis?: Analysis
}

/** Approved and handed on: to the mail app or WhatsApp, or to the email service. 'sent' = older records. */
export const OUTGOING = ['handed_off', 'accepted', 'delivered', 'bounced', 'sent']

export const STATUSES = ['new', 'draft_ready', 'sent', 'replied', 'quoted', 'won', 'lost', 'do_not_contact'] as const
