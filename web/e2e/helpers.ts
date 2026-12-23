import { randomUUID } from 'node:crypto'
import { readFileSync } from 'node:fs'
import type { Page } from '@playwright/test'

/** A run of the lab with a new id, so every test works on its own data. */
export function labRun(
  name: string,
  commitMessage?: string,
): { name: string; mimeType: string; buffer: Buffer } {
  const upload = JSON.parse(
    readFileSync(new URL(`../../lab/data/${name}.json`, import.meta.url), 'utf8'),
  ) as {
    run: { ci_run_id: string; commit_message: string }
  }
  upload.run.ci_run_id = randomUUID()
  if (commitMessage) upload.run.commit_message = commitMessage
  return { name: `${name}.json`, mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(upload)) }
}

export async function openDemo(page: Page): Promise<void> {
  await page.goto('/')
  await page.getByRole('button', { name: 'Open the demo' }).click()
  await page.getByRole('heading', { name: 'Test runs' }).waitFor()
}

/** Uploads a run and opens its first failure. */
export async function openFailure(page: Page, name: string, commitMessage?: string): Promise<void> {
  await openDemo(page)
  await page.getByLabel('Upload a run').setInputFiles(labRun(name, commitMessage))
  await page.getByText('did not pass, with').waitFor()
  await page.getByRole('main').getByRole('listitem').first().getByRole('link').click()
  await page.getByRole('heading', { level: 1 }).waitFor()
}
