import { expect, test } from '@playwright/test'
import { openDemo, openFailure } from './helpers'

test('from a red run to a confirmed cause @phone', async ({ page }) => {
  await openFailure(page, 'shop-12')
  await page.getByRole('button', { name: 'Explain this failure' }).click()
  await expect(page.getByText('Collected the evidence')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Timing' })).toBeVisible()

  await page.getByRole('link', { name: 'Show in network' }).click()
  const quote = page.getByRole('region', { name: 'Network' }).locator('mark')
  await expect(quote).toContainText('no answer yet')
  await expect(quote).toBeInViewport()

  await page.getByLabel('Note for next time').fill('Invoices are slow at night')
  await page.getByRole('button', { name: 'Confirm timing' }).click()
  await expect(page.getByText('Confirmed as Timing', { exact: true })).toBeVisible()

  await page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link').last().click()
  await expect(page.getByRole('main').getByRole('listitem').first()).toContainText('Timing confirmed')
})

test('an answer with an invented quote becomes a question for a person', async ({ page }) => {
  await openFailure(page, 'shop-05')
  await page.getByRole('button', { name: 'Explain this failure' }).click()
  await expect(page.getByRole('heading', { name: 'Needs a person' })).toBeVisible()
  await page.getByText('How it got there').click()
  await expect(page.getByText('Removed a quote that is not in the evidence')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Choose a cause' })).toBeDisabled()
})

test('a dead server is explained by a rule, without the model', async ({ page }) => {
  await openFailure(page, 'shop-13')
  await expect(page.getByText('and 5 more tests with the same error')).toBeVisible()
  await page.getByRole('button', { name: 'Explain this failure' }).click()
  await expect(page.getByRole('heading', { name: 'Environment' })).toBeVisible()
  await expect(page.getByText('Answered by a written rule')).toBeVisible()
})

test('says so when the model is down, and offers another try', async ({ page }) => {
  await openFailure(page, 'shop-12', 'checkout-model-down')
  await page.getByRole('button', { name: 'Explain this failure' }).click()
  await expect(page.getByRole('alert')).toContainText('No answer this time. The model server answered 400')
  await expect(page.getByRole('button', { name: 'Explain again' })).toBeEnabled()
})

test('a page that is reloaded in the middle still ends with the answer', async ({ page }) => {
  await openFailure(page, 'shop-07')
  await page.getByRole('button', { name: 'Explain this failure' }).click()
  await expect(page.getByText('Collected the evidence')).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Product bug' })).toBeVisible()
})

test('answers a question from the docs, with its source @phone', async ({ page }) => {
  await openDemo(page)
  await page.getByRole('link', { name: 'Ask the docs' }).click()
  await page.getByLabel('Your question').fill('page.waitForResponse example')
  await page.keyboard.press('Enter')
  await expect(page.getByText('Wait for the response with')).toBeVisible()
  await page.getByRole('link', { name: 'Source 1' }).click()
  await expect(page).toHaveURL(/#source-1$/)
  const source = page.locator('#source-1').getByRole('link')
  await expect(source).toHaveAttribute('href', /^https:\/\/playwright\.dev\/docs\//)
})

test('every page survives a reload', async ({ page }) => {
  await openDemo(page)
  // The server has routes of its own, and none of them may hide a page.
  for (const [path, heading] of [
    ['/docs', 'Ask the Playwright docs'],
    ['/quality', 'How often is it right?'],
  ] as const) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1, name: heading })).toBeVisible()
  }
})

test('refuses a file that is not a run', async ({ page }) => {
  await openDemo(page)
  const file = { name: 'notes.json', mimeType: 'application/json', buffer: Buffer.from('{"hello": 1}') }
  await page.getByLabel('Upload a run').setInputFiles(file)
  await expect(page.getByRole('alert')).toBeVisible()
})
