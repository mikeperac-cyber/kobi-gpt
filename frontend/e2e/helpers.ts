import { expect, request as pwRequest, type APIRequestContext, type Page } from '@playwright/test'

// Seed test accounts: with DATABASE_URL=mongomock:// and SEED_PASSWORD empty the password is the documented demo default.
// Same default as playwright.config.ts; override both with E2E_BASE_URL.
const BASE = process.env.E2E_BASE_URL ?? `http://localhost:${process.env.E2E_PORT ?? '5173'}`
export const PASS = process.env.SEED_PASSWORD || 'demo12345'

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

// Return Gaziantep to its clean seed state so reruns against a reused server start the same way.
export async function resetDemo() {
  expect((await (await session('admin@kobi-gpt.local')).post('/api/demo/reset/gaziantep')).ok()).toBeTruthy()
  // The language choice is saved on the account; the English test must not leak into the next test.
  expect((await (await session('bozkurt@demo.local')).patch('/api/auth/me', { data: { ui_language: 'tr' } })).ok()).toBeTruthy()
}

// Same end state as login() without the form: reuses the run's cached API session, so tests that are not about signing in
// stay clear of the login rate limit.
export async function loginFast(page: Page, email: string) {
  const { cookies } = await (await session(email)).storageState()
  await page.context().addCookies(cookies)
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'İhracat Panosu' })).toBeVisible()
}
