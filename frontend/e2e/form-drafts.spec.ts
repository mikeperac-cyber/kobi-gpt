import { expect, test } from '@playwright/test'
import { loginFast, resetDemo } from './helpers'

test.beforeEach(async () => { await resetDemo() })

// The test backend has no AI key: the draft answers are faked here. Nothing is saved until the producer saves.
test('a pasted business card fills the new-buyer form, the producer still saves it', async ({ page }) => {
  await loginFast(page, 'bozkurt@demo.local')
  await page.route('**/api/drafts/lead', (route) => route.fulfill({ json: { source: 'llm', draft: {
    company_name: 'Müller Feinkost GmbH', country: 'AT', contact_name: 'Hans Weber', email: 'hans@mueller.at', website: null, notes: 'Fuar' } } }))
  await page.goto('/leads')
  await page.getByRole('button', { name: 'Elle ekle' }).click()
  await page.getByLabel('Yapıştırın veya anlatın, formu biz dolduralım').fill('Hans Weber, Müller Feinkost GmbH, Wien, hans@mueller.at')
  await page.getByRole('button', { name: 'Formu doldur' }).click()
  await expect(page.getByText('Formu doldurduk.', { exact: false })).toBeVisible()
  await expect(page.getByLabel('Firma adı')).toHaveValue('Müller Feinkost GmbH')
  await expect(page.getByLabel('Ülke kodu (ör. DE)')).toHaveValue('AT')
  await expect(page.getByLabel('İletişim kişisi')).toHaveValue('Hans Weber')
})

test('a spoken or typed payment sentence fills the cash form; without the AI the producer is told', async ({ page }) => {
  await loginFast(page, 'bozkurt@demo.local')
  await page.goto('/cash')
  await page.getByRole('button', { name: '+ Ekle' }).first().click()
  const box = page.getByLabel('Yapıştırın veya anlatın, formu biz dolduralım')
  await box.fill("Müller GmbH 12.500 euro 15 Ocak'ta ödeyecek")
  await page.getByRole('button', { name: 'Formu doldur' }).click() // real backend, no AI key
  await expect(page.getByText('Şu an dolduramadık', { exact: false })).toBeVisible()
  await page.route('**/api/drafts/money_item', (route) => route.fulfill({ json: { source: 'llm', draft: {
    kind: 'receivable', counterparty: 'Müller GmbH', amount: 12500, currency: 'EUR', due_date: '2027-01-15',
    issue_date: null, invoice_no: null, description: null, category: null } } }))
  await page.getByRole('button', { name: 'Formu doldur' }).click()
  await expect(page.getByLabel('Cari adı (müşteri veya tedarikçi)')).toHaveValue('Müller GmbH')
  await expect(page.getByLabel('Tutar', { exact: true })).toHaveValue(/12[.,]?500/)
  await expect(page.getByLabel('Para birimi')).toHaveValue('EUR')
})
