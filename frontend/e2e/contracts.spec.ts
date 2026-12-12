import { expect, test } from '@playwright/test'
import { freshProducer, loginAs, loginFast } from './helpers'

let me = ''
test.beforeEach(async () => { me = await freshProducer() })

const FIELDS = { contract_date: '2026-12-10', seller_name: 'Bozkurt Antep Fıstığı', seller_city: 'Gaziantep', buyer_name: 'Müller GmbH',
  buyer_country: 'DE', purpose: '', term_years: 40, governing_law: 'tr', forum: 'istac' }
const ok = (code: string, field: string | null = null) => ({ code, ok: true, field })
const BAD = { id: 'c1', lead_id: 'L', quote_id: null, kind: 'nda', status: 'draft', source: 'records', langs: ['tr', 'de'], template_reviewed: false,
  created_at: '2026-12-10T10:00:00', final_at: null, notes: '', fields: FIELDS,
  checks: [ok('required'), ok('seller_matches'), ok('buyer_matches'), ok('governing_law_known'), ok('forum_known'), { code: 'term_range', ok: false, field: null }] }
const GOOD = { ...BAD, fields: { ...FIELDS, term_years: 2 }, checks: BAD.checks.map((c) => ({ ...c, ok: true })) }

test('the producer prepares an NDA, fixes a failing check and can download it', async ({ page }) => {
  await loginFast(page, me)
  const leads = await (await page.request.get('/api/leads')).json() as { id: string }[]
  let patched: Record<string, unknown> | null = null
  await page.route(/\/api\/contracts(\?.*)?$/, (route) => route.request().method() === 'POST'
    ? route.fulfill({ json: { job_id: 'j1' } }) : route.fulfill({ json: [] }))
  await page.route('**/api/jobs/j1', (route) => route.fulfill({ json: { _id: 'j1', status: 'done', result: { contract: BAD }, steps: [] } }))
  await page.route('**/api/contracts/c1', async (route) => {
    if (route.request().method() === 'PATCH') { patched = route.request().postDataJSON(); return route.fulfill({ json: GOOD }) }
    return route.fulfill({ json: BAD })
  })

  await page.goto(`/leads/${leads[0].id}`)
  const card = page.getByRole('region', { name: 'Sözleşmeler' })
  await card.getByRole('button', { name: 'Gizlilik sözleşmesi hazırla' }).click()
  await card.getByRole('button', { name: 'Hazırla', exact: true }).click()

  await expect(page).toHaveURL(/\/contracts\/c1$/)
  await expect(page.getByText('Şablon henüz hukukçu tarafından onaylanmadı.')).toBeVisible()
  await expect(page.getByText('Süre 1 ile 10 yıl arasında olmalı.')).toBeVisible()
  await expect(page.getByRole('link', { name: 'PDF indir (taslak)' })).toHaveCount(0)
  await page.getByLabel('Süre (yıl)').fill('2')
  await page.getByRole('button', { name: 'Kaydet' }).click()
  await expect(page.getByText('Süre 1 ile 10 yıl arasında olmalı.')).toHaveCount(0)
  expect((patched as unknown as { fields: { term_years: number } }).fields.term_years).toBe(2)
  await expect(page.getByRole('link', { name: 'PDF indir (taslak)' })).toHaveAttribute('href', '/api/contracts/c1/pdf')
})

test('the admin marks a contract template as reviewed with a note', async ({ page }) => {
  await loginAs(page, 'admin@kobi-gpt.local')
  let put: unknown = null
  await page.route('**/api/admin/contract-templates', (route) => route.fulfill({ json: [
    { kind: 'nda', version: 1, title: { tr: 'Karşılıklı Gizlilik Sözleşmesi', en: 'Mutual NDA', de: 'NDA' }, reviewed: false, reviewed_at: null, note: null }] }))
  await page.route('**/api/admin/contract-templates/nda/1/review', async (route) => { put = route.request().postDataJSON(); await route.fulfill({ json: { reviewed: true } }) })
  await page.goto('/admin/contract-templates')
  await page.getByLabel('Not').fill('Av. Demir inceledi')
  await page.getByRole('button', { name: 'Hukukçu onayladı' }).click()
  await expect.poll(() => put).toEqual({ note: 'Av. Demir inceledi' })
})
