import { expect, test } from '@playwright/test'
import { freshProducer, login } from './helpers'

let me = ''
test.beforeEach(async () => { me = await freshProducer() })

test('main path: login, generate storefront, leads, approvals', async ({ page }) => {
  await login(page, me)

  await page.goto('/storefront')
  await page.getByRole('button', { name: 'Vitrini oluştur' }).click()
  await expect(page.getByText('Vitrininizi düzenleyin')).toBeVisible({ timeout: 45_000 })
  // the German market gets a German preview (template fallback: no AI here), never the Turkish product name
  const preview = page.locator('.buyer-look').first()
  await expect(preview.getByText('Über uns').first()).toBeVisible()
  await expect(preview.getByText('Kavrulmuş Antep fıstığı')).toHaveCount(0)

  await page.goto('/leads')
  await expect(page.getByRole('heading', { name: 'Alıcılar' })).toBeVisible()
  await expect(page.locator('tbody tr').first()).toBeVisible() // the account's buyer is listed

  await page.goto('/approvals')
  await expect(page.locator('main')).not.toBeEmpty()
})

test('language switch to English', async ({ page }) => {
  await login(page, me)
  await page.getByRole('button', { name: 'EN' }).click()
  await expect(page.getByRole('heading', { name: 'İhracat Panosu' })).toBeHidden()
})

test('unknown public storefront shows not-found, not a crash', async ({ page }) => {
  await page.goto('/s/does-not-exist')
  await expect(page.getByText(/does not exist|existiert nicht/)).toBeVisible()
})
