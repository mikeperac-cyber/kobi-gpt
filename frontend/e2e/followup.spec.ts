import { expect, test, type Route } from '@playwright/test'
import { freshProducer, loginFast } from './helpers'

let me = ''
test.beforeEach(async () => { me = await freshProducer() })

// A fresh account cannot have a five-day-old email, so the server's "follow-up due" answers are faked here.
// The due rule itself is tested in backend/tests/test_followups.py; this test covers the screens.
test('a buyer with no reply after 5 days gets a follow-up draft in the approval queue', async ({ page }) => {
  await loginFast(page, me)
  const due = { step: 1, since: '2026-12-01T09:00:00Z', message_id: 'm0' }
  let drafted: Record<string, unknown> | null = null
  const withDue = async (route: Route) => {
    if (route.request().method() !== 'GET') return route.fallback()
    const res = await route.fetch()
    const add = (l: Record<string, unknown>) => ({ ...l, status: 'sent', followup_due: drafted ? null : due })
    const j = await res.json()
    await route.fulfill({ response: res, json: Array.isArray(j) ? j.map(add) : add(j) })
  }
  await page.route('**/api/leads?*', withDue)
  await page.route(/\/api\/leads\/[0-9a-f]{24}$/, withDue)
  await page.route('**/api/leads/*/followup', async (route) => {
    const id = route.request().url().split('/').at(-2)!
    drafted = { id: 'f1', lead_id: id, direction: 'outbound', kind: 'followup', language: 'de', subject: 'Kurze Nachfrage',
      body: 'Guten Tag Herr Müller, haben Sie unser Angebot erhalten?', body_tr: 'Merhaba Bay Müller, teklifimizi aldınız mı?',
      status: 'draft', created_at: '2026-12-12T09:00:00Z',
      lead: { id, company_name: 'Müller GmbH', email: 'hans@mueller.test', country: 'DE', contact_name: 'Hans Müller' } }
    await route.fulfill({ json: drafted })
  })
  await page.route('**/api/approvals', async (route) => {
    const res = await route.fetch(); const j = await res.json()
    await route.fulfill({ response: res, json: { ...j, messages: drafted ? [...j.messages, drafted] : j.messages } })
  })
  await page.goto('/leads')
  const row = page.locator('tbody tr', { hasText: 'Müller GmbH' })
  await expect(row.getByText('Takip zamanı')).toBeVisible()
  await row.getByRole('link', { name: 'Müller GmbH' }).click()
  await page.getByRole('button', { name: 'Takip e-postası hazırla' }).click()
  await expect(page.getByRole('heading', { name: 'Takip e-postası taslağı' })).toBeVisible()
  await page.goto('/approvals')
  await expect(page.getByText('Takip e-postası', { exact: true })).toBeVisible()
})
