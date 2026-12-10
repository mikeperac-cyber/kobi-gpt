import { expect, test, type Page } from '@playwright/test'
import { PASS } from './helpers'

async function register(page: Page) {
  const email = `setup-${Date.now()}@test.local`
  await page.goto('/register')
  await page.getByLabel('Ad soyad').fill('Ayşe Yılmaz')
  await page.getByLabel('E-posta').fill(email)
  await page.getByLabel('Şifre').fill(PASS)
  await page.getByRole('checkbox').check()
  await page.getByRole('button', { name: 'Hesap oluştur' }).click()
  await expect(page).toHaveURL(/\/onboarding$/)
  return email
}

const SAID = "Denizli'de 2010'dan beri pamuklu havlu üretiyoruz, 18 kişiyiz."

test('setup starts with "tell us"; the AI draft fills the forms for the producer to check', async ({ page }) => {
  const email = await register(page)
  await page.route('**/api/onboarding/draft', (route) => route.fulfill({ json: { source: 'llm', draft: {
    company: { name: 'Yılmaz Tekstil', city: 'Denizli', sector: 'tekstil', description_tr: 'Pamuklu havlu üretimi.',
      founded_year: 2010, employee_count: 18, certifications: ['OEKO-TEX'], min_order_note: null },
    product: { name_tr: 'Pamuklu havlu', description_tr: null, material_or_ingredients: 'pamuk', unit: 'adet' } } } }))
  await expect(page.getByRole('heading', { name: 'Bize işinizi anlatın' })).toBeVisible()
  await expect(page.getByText('Adım 1 / 4')).toBeVisible()
  await page.getByLabel('İşinizi kendi sözlerinizle anlatın').fill(SAID)
  await page.getByRole('button', { name: 'Formları benim için doldur' }).click()
  await expect(page.getByText('Lütfen kontrol edin, eksik veya yanlış olanları düzeltin.', { exact: false })).toBeVisible()
  await expect(page.getByLabel('Firma adı')).toHaveValue('Yılmaz Tekstil')
  await expect(page.getByLabel('Şehir')).toHaveValue('Denizli')
  await expect(page.getByLabel('Çalışan sayısı')).toHaveValue('18')
  await expect(page.getByRole('textbox', { name: 'E-posta' })).toHaveValue(email)
  await page.getByLabel('Telefon').fill('+90 258 000 00 00')
  await page.getByRole('button', { name: 'Devam' }).click()
  await expect(page.getByText('Adım 3 / 4')).toBeVisible()
  await expect(page.getByRole('textbox', { name: /Ürün adı/ })).toHaveValue('Pamuklu havlu')
})

test('without the AI the producer is told and fills the forms; skipping works too', async ({ page }) => {
  const email = await register(page)
  await page.getByRole('button', { name: 'Formları benim için doldur' }).click()
  await expect(page.getByText('Lütfen en az bir cümle yazın.')).toBeVisible() // empty text is caught first
  await page.getByLabel('İşinizi kendi sözlerinizle anlatın').fill(SAID)
  await page.getByRole('button', { name: 'Formları benim için doldur' }).click() // test backend has no AI key
  await expect(page.getByText('Şu an taslak hazırlayamadık', { exact: false })).toBeVisible()
  await expect(page.getByLabel('Firma adı')).toHaveValue('')
  await page.getByRole('button', { name: 'Geri' }).click()
  await page.getByRole('button', { name: 'Formları kendim dolduracağım' }).click()
  await expect(page.getByText('Adım 2 / 4')).toBeVisible()
  await expect(page.getByRole('textbox', { name: 'E-posta' })).toHaveValue(email)
})
