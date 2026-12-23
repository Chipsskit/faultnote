// Plants each fault, runs the tests, and saves what CI would upload.
//   node generate.mjs              every fault and the healthy history
//   node generate.mjs shop-05      one fault
import { spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { startLoans } from './apps/loans.mjs'
import { startShop } from './apps/shop.mjs'
import { faults, history } from './faults.mjs'

const PORT = 4310
const start = { shop: startShop, loans: startLoans }
const data = new URL('./data/', import.meta.url)
const only = process.argv.slice(2)

/** An id such as "shop-05" would tell the model which case it is looking at. */
const neutralId = (text) => createHash('sha256').update(`faultnote:${text}`).digest('hex').slice(0, 12)

/** One run every six hours, ending just before the planted fault. */
const startedAt = (stepsBack) => new Date(Date.UTC(2026, 11, 22, 18) - stepsBack * 6 * 3_600_000).toISOString()

async function run({ app, id, commit, files, stepsBack, ...fault }) {
  const server = fault.server === false ? null : await start[app](PORT, (name) => name === fault.switch)
  const file = new URL(`${id}.json`, data)
  await new Promise((resolve) => {
    spawn('npx', ['playwright', 'test'], {
      cwd: new URL('.', import.meta.url),
      stdio: ['ignore', 'ignore', 'inherit'],
      env: {
        ...process.env,
        LAB_APP: app,
        LAB_URL: fault.baseURL ?? `http://127.0.0.1:${PORT}`,
        LAB_UPLOAD: file.pathname,
        FAULTNOTE_RUN_ID: neutralId(id),
        FAULTNOTE_BRANCH: 'main',
        FAULTNOTE_COMMIT_SHA: neutralId(`${id}:commit`),
        FAULTNOTE_COMMIT_MESSAGE: commit,
        FAULTNOTE_CHANGED_FILES: files.join('\n'),
        FAULTNOTE_STARTED_AT: startedAt(stepsBack),
      },
    }).on('exit', resolve)
  })
  if (server?.listening) {
    server.closeAllConnections()
    await new Promise((resolve) => server.close(resolve))
  }
  const { tests } = JSON.parse(readFileSync(file, 'utf8'))
  const count = (status) => tests.filter((test) => test.status === status).length
  console.log(`${id.padEnd(18)} ${count('passed')} passed, ${count('failed')} failed, ${count('flaky')} flaky`)
}

const healthyRuns = Object.entries(history).flatMap(([app, commits]) =>
  commits.map((entry, index) => ({
    app,
    id: `${app}-history-${index + 1}`,
    files: [`apps/${app}/page.js`],
    stepsBack: commits.length - index,
    ...(typeof entry === 'string' ? { commit: entry } : entry),
  })),
)

mkdirSync(data, { recursive: true })
for (const item of [...healthyRuns, ...faults.map((fault) => ({ ...fault, stepsBack: 0 }))]) {
  if (!only.length || only.includes(item.id)) await run(item)
}
writeFileSync(new URL('answer-key.json', data), JSON.stringify(faults.map(({ id, app, cause, why }) => ({ id, app, cause, why })), null, 2))
