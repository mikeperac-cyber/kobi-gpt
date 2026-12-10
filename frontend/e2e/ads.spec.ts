import { expect, test } from '@playwright/test'
import { loginFast } from './helpers'

const V = (headline: string) => ({ headline, body: 'Direkt vom Hersteller.', body_tr: 'Doğrudan üreticiden.', cta: 'quote', hashtags: ['Pistazien'] })
const AD = { id: 'a1', product_id: 'p', country: 'DE', language: 'de', source: 'llm', created_at: '2026-12-10T10:00:00',
  audience_note: 'Almanya’daki kuruyemiş ithalatçıları', variants: [V('Pistazien aus Gaziantep'), V('Geröstete Pistazien'), V('Frische Ernte')] }
// 1×1 transparent PNG
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=', 'base64')

test('the producer prepares ads, edits one and switches the image format', async ({ page }) => {
  await loginFast(page, 'bozkurt@demo.local')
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
  await page.getByRole('navigation', { name: 'Ana menü' }).getByRole('link', { name: 'Reklam Stüdyosu' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Reklam Stüdyosu' })).toBeVisible()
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
