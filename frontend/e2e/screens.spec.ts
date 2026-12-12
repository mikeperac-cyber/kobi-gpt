import { expect, test, type Page } from '@playwright/test'
import { freshProducer, loginAs, loginFast } from './helpers'

// On-demand screenshot sweep of every page in the trade-house look: SCREENS=1 npx playwright test e2e/screens.spec.ts
// Shots land in test-results/screens/ (gitignored). One sign-in per account, never per route (login rate limit).
test.skip(!process.env.SCREENS, 'set SCREENS=1 to run the sweep')

const SIZES = [{ width: 375, height: 812 }, { width: 1280, height: 800 }]

async function sweep(page: Page, routes: string[]) {
  for (const route of routes) {
    for (const size of SIZES) {
      await page.setViewportSize(size)
      await page.goto(route)
      await page.waitForLoadState('networkidle')
      const name = (route === '/' ? 'home' : route.slice(1).replace(/[/]/g, '_'))
      await page.screenshot({ path: `test-results/screens/${name}-${size.width}.png`, fullPage: true })
      // soft: one sideways-scrolling page must not hide the shots of the others
      expect.soft(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `${route} @${size.width} scrolls sideways`).toBe(true)
    }
  }
}

let me = ''
test.beforeEach(async () => { me = await freshProducer() })

test('producer pages', async ({ page }) => {
  await loginFast(page, me)
  await sweep(page, ['/', '/command-center', '/cash', '/company', '/products', '/storefront', '/compliance', '/leads', '/approvals', '/pipeline', '/account'])
})

test('admin pages', async ({ page }) => {
  await loginAs(page, 'admin@kobi-gpt.local')
  await sweep(page, ['/admin/kb', '/admin/stats', '/admin/verifications', '/admin/logistics-rates'])
})

test('signed-out landing page', async ({ page }) => {
  for (const lang of ['tr', 'en']) {
    for (const size of SIZES) {
      await page.setViewportSize(size)
      await page.goto('/')
      const en = page.getByRole('button', { name: 'EN' })
      await expect(en).toBeVisible() // the page is lazy-loaded
      if (lang === 'en') await en.click()
      await page.waitForLoadState('networkidle')
      await page.screenshot({ path: `test-results/screens/landing-${lang}-${size.width}.png`, fullPage: true })
      expect.soft(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `landing ${lang} @${size.width} scrolls sideways`).toBe(true)
    }
    await page.evaluate(() => localStorage.clear())
  }
})

test('signed-out pages', async ({ page }) => {
  await sweep(page, ['/login', '/register', '/privacy', '/s/does-not-exist'])
})
