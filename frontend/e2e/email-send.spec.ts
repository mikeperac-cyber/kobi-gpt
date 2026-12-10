import { expect, test } from '@playwright/test'
import { loginFast, resetDemo } from './helpers'

test.beforeEach(async () => { await resetDemo() })

// The test backend has no email service, so the real approve would open a mail app: the approve answer is faked
// as "sent by the app" (what the backend returns with EMAIL_PROVIDER=resend). Nothing leaves the machine.
test('when the app sends the email itself, approving says where it went and opens no mail app', async ({ page }) => {
  await loginFast(page, 'bozkurt@demo.local')
  const leads = await (await page.request.get('/api/leads')).json()
  const lead = leads.find((l: { email?: string }) => l.email)
  expect((await page.request.post(`/api/leads/${lead.id}/draft`, { data: { tone: [] } })).ok()).toBeTruthy()
  await page.route('**/api/approvals', async (route) => {
    const res = await route.fetch()
    await route.fulfill({ response: res, json: { ...(await res.json()), direct_send: true } })
  })
  await page.route('**/api/messages/*/approve', (route) => route.fulfill({ json: { status: 'sent', delivery_channel: 'resend' } }))
  await page.goto('/approvals')
  await expect(page.getByText('Onayladığınızda e-posta alıcıya hemen gönderilir.', { exact: false })).toBeVisible()
  await page.getByRole('button', { name: 'Onayla ve E-postayla Gönder' }).click()
  await expect(page.getByText(`${lead.email} adresine gönderildi. Alıcının cevabı sizin e-posta kutunuza gelecek.`)).toBeVisible()
  await expect(page.getByText('E-posta uygulamanıza aktarıldı')).toHaveCount(0)
  await expect(page.getByText('Onay bekleyen bir şey yok.')).toBeVisible()
})

test('without an email service the screen still explains the mail-app hand-off', async ({ page }) => {
  await loginFast(page, 'bozkurt@demo.local')
  await page.goto('/approvals')
  await expect(page.getByText('Onayladığınızda e-posta uygulamanız açılır', { exact: false })).toBeVisible()
})
