import { expect, request as pwRequest, type APIRequestContext, type Page } from '@playwright/test'

// The seeded admin: with DATABASE_URL=mongomock:// and SEED_PASSWORD empty its password is the dev default.
// Same default as playwright.config.ts; override both with E2E_BASE_URL.
const BASE = process.env.E2E_BASE_URL ?? `http://localhost:${process.env.E2E_PORT ?? '5173'}`
export const PASS = process.env.SEED_PASSWORD || 'dev12345'

export async function login(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('E-posta').fill(email)
  await page.getByLabel('Şifre').fill(PASS)
  await page.getByRole('button', { name: 'Giriş yap' }).click()
  await expect(page.getByRole('heading', { name: 'İhracat Panosu' })).toBeVisible()
}

// Sign in without expecting the dashboard (accounts without a company land on setup, or on an admin page).
export async function loginAs(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('E-posta').fill(email)
  await page.getByLabel('Şifre').fill(PASS)
  await page.getByRole('button', { name: 'Giriş yap' }).click()
  await expect(page).not.toHaveURL(/\/login/)
}

// One API session per account for the whole run: the login endpoint allows 10 attempts per minute per account.
const sessions = new Map<string, Promise<APIRequestContext>>()
function session(email: string) {
  if (!sessions.has(email)) {
    sessions.set(email, (async () => {
      const ctx = await pwRequest.newContext({ baseURL: BASE })
      expect((await ctx.post('/api/auth/login', { data: { email, password: PASS } })).ok()).toBeTruthy()
      return ctx
    })())
  }
  return sessions.get(email)!
}

const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==', 'base64')
let made = 0

// A new producer for each test, made through the real API: a Gaziantep pistachio company with a German market,
// one product and one buyer (Müller GmbH). Every test starts clean, so nothing needs resetting. Returns the email.
export async function freshProducer(): Promise<string> {
  const email = `p${Date.now()}-${++made}@firma.test`
  const ctx = await pwRequest.newContext({ baseURL: BASE })
  expect((await ctx.post('/api/auth/register', { data: { name: 'Ayşe Bozkurt', email, password: PASS, kvkk_consent: true } })).ok()).toBeTruthy()
  const photo = await ctx.post('/api/uploads/image', { multipart: { file: { name: 'p.png', mimeType: 'image/png', buffer: PNG } } })
  expect(photo.ok()).toBeTruthy()
  const r = await ctx.post('/api/onboarding', { data: {
    company: { name: 'Bozkurt Gıda', city: 'Gaziantep', sector: 'gida', description_tr: 'Antep fıstığı işliyoruz.', founded_year: 2005,
      employee_count: 25, certifications: ['ISO 22000'], contact: { phone: '+90 342 000 00 00', email: 'info@bozkurt.test', website: null },
      logo_url: null, min_order_note: 'Min. 1 palet' },
    product: { name_tr: 'Kavrulmuş Antep fıstığı', description_tr: 'Kabuklu, kavrulmuş', material_or_ingredients: 'fıstık', unit: 'kg',
      moq: 500, unit_weight_kg: 1, price_floor: 9.5, photos: [(await photo.json()).url] },
    market: { country_code: 'DE' } } })
  expect(r.ok()).toBeTruthy()
  expect((await ctx.post('/api/leads', { data: { company_name: 'Müller GmbH', country: 'DE', contact_name: 'Hans Müller',
    email: 'hans@mueller.test', source_note: 'Fuar kartvizit' } })).ok()).toBeTruthy()
  sessions.set(email, Promise.resolve(ctx))
  return email
}

// Same end state as login() without the form: reuses the run's cached API session, so tests that are not about signing in
// stay clear of the login rate limit.
export async function loginFast(page: Page, email: string) {
  const { cookies } = await (await session(email)).storageState()
  await page.context().addCookies(cookies)
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'İhracat Panosu' })).toBeVisible()
}
