import { expect, test, type Page } from '@playwright/test'
import { loginFast, resetDemo } from './helpers'

test.beforeEach(async () => { await resetDemo() })

const steps = ['queries', 'search', 'read_sites', 'qualify'].map((key) => ({ key, status: 'done', elapsed_ms: 10 }))
const cand = (name: string, domain: string, extra: object) => ({
  company_name: name, website: `https://${domain}`, domain, source_url: `https://${domain}/kontakt`, country: 'DE',
  buyer_type: 'importer', fit_reason: 'Importiert Nüsse', evidence: '', email: `info@${domain}`, lead_id: null, ...extra,
})
const JOB = {
  id: 'job1', kind: 'lead_discovery', status: 'done', steps,
  result: {
    product_id: 'p1', country: 'DE', country_name: 'Germany', buyer_type: 'importer', queries: ['q'], seen_domains: ['nuss.de', 'other.de'], reason: null,
    candidates: [
      cand('Nuss Import GmbH', 'nuss.de', { verified: true, fit: 5, phone: '+49401234567', evidence: 'Import von Nüssen' }),
      cand('Other GmbH', 'other.de', { verified: false, fit: null, phone: '' }),
    ],
  },
}

async function stub(page: Page, plan: string) {
  await page.route('**/api/jobs/job1', (r) => r.fulfill({ json: JOB }))
  await page.route('**/api/billing', (r) => r.fulfill({ json: { plan, demo: false, balance: 100, unlimited: false } }))
  await page.route('**/api/saved-searches', (r) => r.request().method() === 'POST'
    ? r.fulfill({ status: 201, json: { id: 's1', active: true } })
    : r.fulfill({ json: [] }))
}

test('finder results show fit, phone, find more and the weekly switch', async ({ page }) => {
  await loginFast(page, 'bozkurt@demo.local')
  await stub(page, 'start')
  await page.goto('/leads?find=job1')
  const first = page.locator('li', { hasText: 'Nuss Import GmbH' })
  await expect(first.getByText('Uygunluk 5/5 (tahmini)')).toBeVisible()
  await expect(first.getByText('+49401234567')).toBeVisible()
  await expect(page.locator('li', { hasText: 'Other GmbH' }).getByText(/Uygunluk/)).toHaveCount(0)

  const more = page.waitForRequest((r) => r.url().endsWith('/api/leads/discover') && r.method() === 'POST')
  await page.route('**/api/leads/discover', (r) => r.fulfill({ json: { job_id: 'job1' } }))
  await page.getByRole('button', { name: '10 alıcı daha bul' }).click()
  expect((await more).postDataJSON()).toMatchObject({ previous_job_id: 'job1', product_id: 'p1', country: 'DE', buyer_type: 'importer' })

  const save = page.waitForRequest((r) => r.url().endsWith('/api/saved-searches') && r.method() === 'POST')
  await page.getByRole('checkbox', { name: 'Her hafta yeniden ara' }).check()
  expect((await save).postDataJSON()).toEqual({ job_id: 'job1' })
})

test('on trial the weekly switch is locked with a link to the plans', async ({ page }) => {
  await loginFast(page, 'bozkurt@demo.local')
  await stub(page, 'trial')
  await page.goto('/leads?find=job1')
  await expect(page.getByRole('checkbox', { name: 'Her hafta yeniden ara' })).toBeDisabled()
  await expect(page.getByRole('link', { name: 'Start planında: her pazartesi yeni alıcılar' })).toBeVisible()
})
