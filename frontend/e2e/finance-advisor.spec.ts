import { expect, test } from '@playwright/test'
import { freshProducer, loginFast } from './helpers'

let me = ''
test.beforeEach(async () => { me = await freshProducer() })

const FINDINGS = [
  { code: 'short_cash', severity: 'high', numbers: { month: '2027-01', amount_try: -12345.67 }, link: '/cash' },
  { code: 'overdue', severity: 'high', numbers: { count: 2, amount_try: 40500, amount_EUR: 1000 }, link: '/cash' },
]
const REVIEW = {
  id: 'r1', source: 'llm', ui_language: 'tr', created_at: '2026-12-10T09:00:00', findings: FINDINGS,
  advice: {
    items: [
      { code: 'short_cash', text: 'Ocak ayında nakit açığı görünüyor; ödemeleri yeniden planlayın.' },
      { code: 'overdue', text: 'İki alacağın vadesi geçti; bu hafta müşterileri arayın.' },
    ],
    ask_accountant: ['Tahsilat için hangi yolları önerirsiniz?'],
  },
}
const FOOTER = 'Bu bir yatırım tavsiyesi değildir. Vergi, kredi ve finansman kararları için mali müşavirinize danışın.'

test('the finance advisor explains findings with numbers, badges and the footer', async ({ page }) => {
  await loginFast(page, me)
  await page.route('**/api/finance/advice', (route) => route.request().method() === 'POST'
    ? route.fulfill({ json: { job_id: 'j1' } }) : route.fulfill({ json: { review: null, stale: true } }))
  await page.route('**/api/jobs/j1', (route) => route.fulfill({ json: { _id: 'j1', status: 'done', result: { review: REVIEW }, steps: [] } }))

  await page.goto('/cash')
  const card = page.getByRole('region', { name: 'Finans danışmanı' })
  await card.getByRole('button', { name: 'Durumumu incele' }).click()
  await expect(card.getByText('Ocak ayında nakit açığı görünüyor; ödemeleri yeniden planlayın.')).toBeVisible()
  await expect(card.getByText('İki alacağın vadesi geçti; bu hafta müşterileri arayın.')).toBeVisible()
  await expect(card.getByText('Acil', { exact: true })).toHaveCount(2)
  await expect(card.getByText('Tahsilat için hangi yolları önerirsiniz?')).toBeVisible()
  await expect(card.getByText(FOOTER, { exact: true })).toBeVisible()
  await expect(card.getByText(/12\.345,67/)).toBeVisible()
  await card.getByRole('listitem').filter({ hasText: 'İki alacağın' }).getByRole('link').click()
  await expect(page).toHaveURL(/\/cash$/)
})

test('the finance advisor asks for cash data first when there is nothing to review', async ({ page }) => {
  await loginFast(page, me)
  await page.route('**/api/finance/advice', (route) => route.request().method() === 'POST'
    ? route.fulfill({ json: { job_id: 'j2' } }) : route.fulfill({ json: { review: null, stale: true } }))
  await page.route('**/api/jobs/j2', (route) => route.fulfill({ json: { _id: 'j2', status: 'done', result: { review: null, empty: true, has_data: false }, steps: [] } }))
  await page.goto('/cash')
  const card = page.getByRole('region', { name: 'Finans danışmanı' })
  await card.getByRole('button', { name: 'Durumumu incele' }).click()
  await expect(card.getByText('Önce nakit planına alacak ve borç ekleyin.')).toBeVisible()
})

test('a healthy cash plan is told all is clear, not to add data', async ({ page }) => {
  await loginFast(page, me)
  await page.route('**/api/finance/advice', (route) => route.request().method() === 'POST'
    ? route.fulfill({ json: { job_id: 'j3' } }) : route.fulfill({ json: { review: null, stale: true } }))
  await page.route('**/api/jobs/j3', (route) => route.fulfill({ json: { _id: 'j3', status: 'done', result: { review: null, empty: true, has_data: true }, steps: [] } }))
  await page.goto('/cash')
  const card = page.getByRole('region', { name: 'Finans danışmanı' })
  await card.getByRole('button', { name: 'Durumumu incele' }).click()
  await expect(card.getByText('Şu an dikkat gerektiren bir bulgu yok.')).toBeVisible()
  await expect(card.getByText('Önce nakit planına alacak ve borç ekleyin.')).toHaveCount(0)
})

