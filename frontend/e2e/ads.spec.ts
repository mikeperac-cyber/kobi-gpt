import { expect, test } from '@playwright/test'
import { freshProducer, loginFast } from './helpers'

let me = ''
test.beforeEach(async () => { me = await freshProducer() })

const V = (headline: string) => ({ headline, body: 'Direkt vom Hersteller.', body_tr: 'Doğrudan üreticiden.', cta: 'quote', hashtags: ['Pistazien'] })
const AD = { id: 'a1', product_id: 'p', country: 'DE', language: 'de', source: 'llm', created_at: '2026-12-10T10:00:00',
  audience_note: 'Almanya’daki kuruyemiş ithalatçıları', variants: [V('Pistazien aus Gaziantep'), V('Geröstete Pistazien'), V('Frische Ernte')] }
// 1×1 transparent PNG
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=', 'base64')

test('the producer prepares ads, edits one and switches the image format', async ({ page }) => {
  await loginFast(page, me)
  let patched: unknown = null
  await page.route('**/api/ads', (route) => route.request().method() === 'POST'
    ? route.fulfill({ json: { job_id: 'j1' } }) : route.fulfill({ json: [] }))
  await page.route('**/api/jobs/j1', (route) => route.fulfill({ json: { _id: 'j1', status: 'done', result: { ad: AD },
    steps: [{ key: 'facts', status: 'done', elapsed_ms: 0 }, { key: 'copy', status: 'done', elapsed_ms: 900 }] } }))
  await page.route('**/api/ads/a1', async (route) => {
    patched = route.request().postDataJSON()
    await route.fulfill({ json: { ...AD, variants: (patched as { variants: unknown[] }).variants } })
  })
  await page.route('**/api/ads/a1/image**', (route) => route.fulfill({ body: PNG, contentType: 'image/png' }))

  await page.goto('/')
  await page.getByRole('navigation', { name: 'Ana menü' }).getByRole('link', { name: 'Reklam stüdyosu' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Reklam stüdyosu' })).toBeVisible()
  await page.getByRole('button', { name: 'Reklam hazırla' }).click()
  const cards = page.getByRole('article')
  await expect(cards).toHaveCount(3)
  await expect(page.getByText('Almanya’daki kuruyemiş ithalatçıları')).toBeVisible()
  await expect(cards.first().getByText('Türkçesi: Doğrudan üreticiden.')).toBeVisible()

  const first = cards.first()
  await first.getByLabel('Başlık').fill('Pistazien direkt ab Werk')
  await first.getByRole('button', { name: 'Kaydet' }).click()
  await expect.poll(() => (patched as { variants: { headline: string }[] } | null)?.variants[0].headline).toBe('Pistazien direkt ab Werk')

  await first.getByRole('radio', { name: 'Yatay' }).check()
  await expect(first.getByRole('img')).toHaveAttribute('src', /format=landscape/)
  await expect(first.getByRole('link', { name: 'İndir (PNG)' })).toHaveAttribute('href', /variant=0&format=landscape/)
})

test('a saved edit survives switching between ads', async ({ page }) => {
  await loginFast(page, me)
  const OLD = { ...AD, id: 'a0', created_at: '2026-12-01T10:00:00', variants: [V('Altes Angebot')] }
  let saved = AD
  await page.route('**/api/ads', (route) => route.request().method() === 'POST'
    ? route.fulfill({ json: { job_id: 'j1' } }) : route.fulfill({ json: [OLD] }))
  await page.route('**/api/jobs/j1', (route) => route.fulfill({ json: { _id: 'j1', status: 'done', result: { ad: AD }, steps: [] } }))
  await page.route('**/api/ads/a1', async (route) => {
    saved = { ...AD, variants: route.request().postDataJSON().variants }
    await route.fulfill({ json: saved })
  })
  await page.route('**/api/ads/*/image**', (route) => route.fulfill({ body: PNG, contentType: 'image/png' }))

  await page.goto('/ads')
  await page.getByRole('button', { name: 'Reklam hazırla' }).click()
  await page.getByRole('article').first().getByLabel('Başlık').fill('Neu bearbeitet')
  await page.getByRole('article').first().getByRole('button', { name: 'Kaydet' }).click()
  await expect(page.getByText('Kaydedildi.')).toBeVisible()
  const earlier = page.getByRole('list').filter({ hasText: 'Almanya' })
  await expect(earlier.getByRole('button')).toHaveCount(2)
  await earlier.getByRole('button').nth(1).click()
  await expect(page.getByRole('article').first().getByLabel('Başlık')).toHaveValue('Altes Angebot')
  await earlier.getByRole('button').first().click()
  await expect(page.getByRole('article').first().getByLabel('Başlık')).toHaveValue('Neu bearbeitet')
})

test('a failed ad job says so', async ({ page }) => {
  await loginFast(page, me)
  await page.route('**/api/ads', (route) => route.request().method() === 'POST'
    ? route.fulfill({ json: { job_id: 'j2' } }) : route.fulfill({ json: [] }))
  await page.route('**/api/jobs/j2', (route) => route.fulfill({ json: { _id: 'j2', status: 'error', steps: [] } }))
  await page.goto('/ads')
  await page.getByRole('button', { name: 'Reklam hazırla' }).click()
  await expect(page.getByText('Bu adım şu an tamamlanamadı. Bilgileriniz duruyor, tekrar deneyebilirsiniz.')).toBeVisible()
})
