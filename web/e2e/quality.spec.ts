import { AxeBuilder } from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { openDemo, openFailure } from './helpers'

const screens: Record<string, (page: Page) => Promise<unknown>> = {
  start: (page) => page.goto('/').then(() => page.getByRole('button', { name: 'Open the demo' }).waitFor()),
  runs: openDemo,
  failure: async (page) => {
    await openFailure(page, 'shop-12')
    await page.getByRole('button', { name: 'Explain this failure' }).click()
    await page.getByRole('heading', { name: 'Timing' }).waitFor()
    await page.getByText('How it got there').click()
  },
  docs: async (page) => {
    await openDemo(page)
    await page.getByRole('link', { name: 'Ask the docs' }).click()
    await page.getByRole('button', { name: /slow request/ }).click()
    await page.getByRole('link', { name: 'Source 1' }).waitFor()
  },
  quality: async (page) => {
    await openDemo(page)
    await page.getByRole('link', { name: 'How often is it right?' }).click()
    await page.getByRole('heading', { name: 'In your project' }).waitFor()
  },
}

for (const [name, open] of Object.entries(screens)) {
  for (const colorScheme of ['light', 'dark'] as const) {
    test(`${name} has no accessibility violations in ${colorScheme} @phone`, async ({ page }) => {
      await page.emulateMedia({ colorScheme })
      await open(page)
      const { violations } = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
        .analyze()
      expect(violations.map(({ id, nodes }) => ({ id, nodes: nodes.map((node) => node.html) }))).toEqual([])
    })
  }

  test(`${name} does not scroll sideways @phone`, async ({ page }) => {
    await open(page)
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    expect(extra).toBeLessThanOrEqual(0)
  })
}

test('the keyboard reaches the content first', async ({ page }) => {
  await openDemo(page)
  await page.reload()
  await page.getByRole('heading', { name: 'Test runs' }).waitFor()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused()
  await page.keyboard.press('Enter')
  await page.keyboard.press('Tab')
  await expect(page.getByLabel('Upload a run')).toBeFocused()
})
