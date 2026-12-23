import type { Page } from '@playwright/test'
import { expect, test } from '../../../reporter/fixture'

async function openDesk(page: Page) {
  await page.goto('/')
  await page.getByRole('button', { name: 'Sign in as analyst' }).click()
  await expect(page.getByText('Signed in as Analyst')).toBeVisible()
}

async function openApplication(page: Page, applicant: string) {
  await openDesk(page)
  await page.getByRole('button', { name: applicant }).click()
  await expect(page.getByRole('heading', { name: applicant })).toBeVisible()
}

test.afterEach(async ({ request }) => {
  await request.post('/api/reset').catch(() => undefined)
})

test('shows the queue after sign-in', async ({ page }) => {
  await openDesk(page)
  await expect(page.getByRole('heading', { name: 'Loan applications' })).toBeVisible()
  await expect(page.getByRole('row')).toHaveCount(4)
})

test('filters the queue by status', async ({ page }) => {
  await openDesk(page)
  await page.getByLabel('Status').selectOption('Pending')
  await expect(page.getByRole('row')).toHaveCount(3)
})

test('shows income, EMI and score', async ({ page }) => {
  await openApplication(page, 'Meera Nair')
  await expect(page.getByText('Score 790')).toBeVisible()
})

test('calculates how much an applicant can borrow', async ({ page }) => {
  await openApplication(page, 'Asha Rao')
  await page.getByRole('button', { name: 'Check eligibility' }).click()
  await expect(page.getByText('Eligible up to ₹12,00,000')).toBeVisible()
})

test('approves an application', async ({ page }) => {
  await openApplication(page, 'Asha Rao')
  await page.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByTestId('decision')).toHaveText('Approved')
})

test('rejects an application with a reason', async ({ page }) => {
  await openApplication(page, 'Imran Shaikh')
  await page.getByLabel('Reason').fill('Low score')
  await page.getByRole('button', { name: 'Reject' }).click()
  await expect(page.getByTestId('decision')).toHaveText('Rejected')
})
