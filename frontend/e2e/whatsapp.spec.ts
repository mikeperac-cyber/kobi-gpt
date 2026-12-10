import { expect, test } from '@playwright/test'
import { loginFast, resetDemo } from './helpers'

test.beforeEach(async () => { await resetDemo() })

const msg = (id: string, company: string, lead: object) => ({
  id, lead_id: `l-${id}`, direction: 'outbound', kind: 'outreach', language: 'de', subject: 'Angebot', body: 'Guten Tag, hier unser Angebot.',
  body_tr: null, status: 'draft', created_at: `2026-12-0${id}T10:00:00Z`, lead: { company_name: company, email: `info@${id}.de`, country: 'DE', ...lead },
})

// Stubbed queue and approve answer: nothing leaves the machine, and the wa.me tab is answered locally.
test('a buyer who wrote gets a WhatsApp button; a cold lead only gets email and the reason', async ({ page, context }) => {
  await loginFast(page, 'bozkurt@demo.local')
  await page.route('**/api/approvals', (r) => r.fulfill({ json: { messages: [
    msg('2', 'Warm GmbH', { phone: '+49401234567', whatsapp_ok: true }),
    msg('1', 'Cold GmbH', { phone: '+49301234567', whatsapp_ok: false }),
  ], quotes: [] } }))
  await page.route('**/api/messages/*/approve', (r) => r.fulfill({ json: { status: 'sent', delivery_channel: 'whatsapp', subject: 'Angebot', body: 'Guten Tag, hier unser Angebot.' } }))
  await context.route('https://wa.me/**', (r) => r.fulfill({ body: 'wa' }))
  await page.goto('/approvals')

  const cold = page.locator('li', { hasText: 'Cold GmbH' })
  await expect(cold.getByRole('button', { name: 'Onayla ve E-postayla Gönder' })).toBeVisible()
  await expect(cold.getByRole('button', { name: "Onayla ve WhatsApp'ta Gönder" })).toHaveCount(0)
  await expect(cold.getByText('WhatsApp, size yazmış alıcılar için. İlk temas e-postayla.')).toBeVisible()

  const warm = page.locator('li', { hasText: 'Warm GmbH' })
  await expect(warm.getByRole('button', { name: 'Onayla ve E-postayla Gönder' })).toBeVisible()
  const approve = page.waitForRequest((r) => r.url().includes('/api/messages/2/approve'))
  const tab = context.waitForEvent('page')
  await warm.getByRole('button', { name: "Onayla ve WhatsApp'ta Gönder" }).click()
  expect((await approve).postDataJSON()).toEqual({ channel: 'whatsapp' })
  const wa = await tab
  await wa.waitForURL(/wa\.me/)
  expect(wa.url()).toMatch(/^https:\/\/wa\.me\/49401234567\?text=Guten/)
  await expect(page.getByText('WhatsApp açıldı. Mesajı orada gönderin.')).toBeVisible()
})

test('a phone added on the lead page is saved in the international form', async ({ page }) => {
  await loginFast(page, 'bozkurt@demo.local')
  const lead = (await (await page.request.get('/api/leads')).json())[0]
  await page.goto(`/leads/${lead.id}`)
  await page.getByRole('button', { name: lead.phone ? 'Değiştir' : 'Ekle' }).click()
  await page.getByRole('textbox', { name: 'Telefon / WhatsApp' }).fill('0049 40 1234567')
  await page.getByRole('button', { name: 'Kaydet' }).click()
  await expect(page.getByText('+49401234567')).toBeVisible()
})

test('when the browser blocks the WhatsApp tab, the approved text stays one tap away', async ({ page }) => {
  await page.addInitScript(() => { window.open = () => null }) // what iOS Safari does after a slow approve
  await loginFast(page, 'bozkurt@demo.local')
  await page.route('**/api/approvals', (r) => r.fulfill({ json: { messages: [msg('2', 'Warm GmbH', { phone: '+49401234567', whatsapp_ok: true })], quotes: [] } }))
  await page.route('**/api/messages/*/approve', (r) => r.fulfill({ json: { status: 'sent', delivery_channel: 'whatsapp', body: 'Guten Tag, hier unser Angebot.' } }))
  await page.goto('/approvals')
  await page.getByRole('button', { name: "Onayla ve WhatsApp'ta Gönder" }).click()
  await expect(page.getByText("Tarayıcı WhatsApp'ı açmadı.", { exact: false })).toBeVisible()
  await expect(page.getByRole('link', { name: "WhatsApp'ı aç" })).toHaveAttribute('href', /^https:\/\/wa\.me\/49401234567\?text=Guten/)
  await expect(page.getByText('WhatsApp açıldı. Mesajı orada gönderin.')).toHaveCount(0)
})
