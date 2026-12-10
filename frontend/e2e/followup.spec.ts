import { expect, test } from '@playwright/test'
import { loginFast, resetDemo } from './helpers'

test.beforeEach(async () => { await resetDemo() })

test('a buyer with no reply after 5 days gets a follow-up draft in the approval queue', async ({ page }) => {
  await loginFast(page, 'bozkurt@demo.local')
  await page.goto('/leads')
  const row = page.locator('tbody tr', { hasText: 'Hanseatische Süßwaren Kontor GmbH' })
  await expect(row.getByText('Takip zamanı')).toBeVisible()
  await row.getByRole('link', { name: 'Hanseatische Süßwaren Kontor GmbH' }).click()
  await page.getByRole('button', { name: 'Takip e-postası hazırla' }).click()
  await expect(page.getByRole('heading', { name: 'Takip e-postası taslağı' })).toBeVisible()
  await page.goto('/approvals')
  await expect(page.getByText('Takip e-postası', { exact: true })).toBeVisible()
})
