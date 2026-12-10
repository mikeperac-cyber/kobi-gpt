import { expect, test } from '@playwright/test'
import { loginAs, loginFast, resetDemo } from './helpers'

test.beforeEach(async () => { await resetDemo() })

const PRICES = { storefront: 10, gtip: 2, form_draft: 1, outreach_draft: 1 }
const PLANS = { trial: { credits: 0, eur: 0 }, start: { credits: 200, eur: 40 }, pro: { credits: 600, eur: 90 }, house: { credits: 0, eur: 0 } }

// The demo company is unlimited; a paying company's numbers are faked here (the rules are tested in backend/tests/test_billing.py).
test('a producer sees their credits, prices and history, and can request a plan', async ({ page }) => {
  await loginFast(page, 'bozkurt@demo.local')
  let billing = { plan: 'trial', period: '2026-12', plan_credits: 0, extra_credits: 59, balance: 59, unlimited: false,
    prices: PRICES, plans: PLANS, pack: { credits: 100, eur: 20 }, open_request: null as null | { want: string; created_at: string },
    history: [{ delta: -1, kind: 'usage', action: 'form_draft', note: '', created_at: '2026-12-10T09:00:00' },
      { delta: 60, kind: 'welcome', action: null, note: '', created_at: '2026-12-09T09:00:00' }] }
  let asked = ''
  await page.route('**/api/billing', (route) => route.fulfill({ json: billing }))
  await page.route('**/api/billing/request', async (route) => {
    asked = route.request().postDataJSON().want
    billing = { ...billing, open_request: { want: asked, created_at: '2026-12-10T10:00:00' } }
    await route.fulfill({ status: 201, json: {} })
  })
  await page.goto('/')
  await page.getByRole('navigation', { name: 'Ana menü' }).getByRole('link', { name: 'Plan ve krediler' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Plan ve krediler' })).toBeVisible()
  await expect(page.getByTestId('balance')).toHaveText('59')
  await expect(page.getByRole('row', { name: /Vitrin oluşturma.*10 kredi/ })).toBeVisible()
  await expect(page.getByText('Hoş geldin kredisi')).toBeVisible()
  await page.getByRole('listitem').filter({ hasText: 'Başlangıç planı' }).getByRole('button', { name: 'İste' }).click()
  await expect(page.getByText('İsteğiniz alındı (Başlangıç planı).', { exact: false })).toBeVisible()
  expect(asked).toBe('start')
})

test('running out of credits says where to get more', async ({ page }) => {
  await loginFast(page, 'bozkurt@demo.local')
  await page.route('**/api/drafts/lead', (route) => route.fulfill({ status: 402,
    json: { detail: { code: 'no_credits', message_key: 'errors.no_credits' } } }))
  await page.goto('/leads')
  await page.getByRole('button', { name: 'Elle ekle' }).click()
  await page.getByLabel('Yapıştırın veya anlatın, formu biz dolduralım').fill('Müller GmbH, Hamburg')
  await page.getByRole('button', { name: 'Formu doldur' }).click()
  await expect(page.getByText("Krediniz yetmiyor. 'Plan ve krediler' sayfasından kredi isteyebilirsiniz.")).toBeVisible()
})

test('the admin grants credits and sees open requests', async ({ page }) => {
  await loginAs(page, 'admin@kobi-gpt.local')
  let granted: unknown = null
  await page.route('**/api/admin/billing', (route) => route.fulfill({ json: {
    companies: [{ id: 'c1', name: 'Yılmaz Tekstil', plan: 'trial', plan_credits: 0, extra_credits: 3, used_this_month: 57, plan_eur: 0, paid_eur: 0 }],
    requests: [{ id: 'r1', company_id: 'c1', company_name: 'Yılmaz Tekstil', email: 'ayse@yilmaz.test', want: 'start', note: '', created_at: '2026-12-10T10:00:00' }],
    config: { prices: PRICES, plans: PLANS } } }))
  await page.route('**/api/admin/billing/c1/grant', async (route) => { granted = route.request().postDataJSON(); await route.fulfill({ json: { ok: true } }) })
  await page.goto('/admin/billing')
  await expect(page.getByRole('heading', { level: 1, name: 'Krediler ve planlar' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'ayse@yilmaz.test' })).toBeVisible()
  await page.getByLabel('Kredi', { exact: true }).fill('200')
  await page.getByLabel('Not').fill('EFT 10.12')
  await page.getByLabel('Ödenen €').fill('40')
  await page.getByRole('button', { name: 'Kredi ekle' }).click()
  await expect.poll(() => granted).toEqual({ credits: 200, note: 'EFT 10.12', eur: 40 })
})
