import type { Page } from '@playwright/test'
import { expect, test } from '../../../reporter/fixture'

async function signIn(page: Page) {
  await page.goto('/')
  await page.getByLabel('Email').fill('asha@example.com')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText('Hello, asha')).toBeVisible()
}

async function addToCart(page: Page, product: string) {
  await page.getByRole('listitem').filter({ hasText: product }).getByRole('button', { name: 'Add to cart' }).click()
}

test('greets the customer after sign-in', async ({ page }) => {
  await signIn(page)
  await expect(page.getByRole('heading', { name: 'Products' })).toBeVisible()
})

test('lists every product', async ({ page }) => {
  await signIn(page)
  await expect(page.getByRole('listitem')).toHaveCount(3)
  await expect(page.getByRole('listitem').last()).toContainText('Notebook')
})

test('finds a product in any letter case', async ({ page }) => {
  await signIn(page)
  await page.getByLabel('Search').fill('blue mug')
  await expect(page.getByRole('listitem')).toHaveCount(1)
})

test('counts products in the cart', async ({ page }) => {
  await signIn(page)
  await addToCart(page, 'Desk Lamp')
  await expect(page.getByTestId('cart-count')).toHaveText('1')
})

test('multiplies price by quantity', async ({ page }) => {
  await signIn(page)
  await addToCart(page, 'Blue Mug')
  await addToCart(page, 'Blue Mug')
  await expect(page.getByTestId('cart-count')).toHaveText('2')
  await expect(page.getByText('Total:')).toHaveText('Total: ₹500')
})

test('places an order', async ({ page }) => {
  await signIn(page)
  await addToCart(page, 'Blue Mug')
  await expect(page.getByTestId('cart-count')).toHaveText('1')
  await page.getByRole('button', { name: 'Place order' }).click()
  await expect(page.getByText('Order 1001 placed')).toBeVisible()
})
