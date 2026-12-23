// A few helpers shared by the two demo apps. No framework, so the lab needs nothing but Node.
import { createServer } from 'node:http'

export const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

export async function readBody(request) {
  let text = ''
  for await (const chunk of request) text += chunk
  return text ? JSON.parse(text) : {}
}

export function json(response, status, body) {
  response.writeHead(status, { 'content-type': 'application/json' })
  response.end(JSON.stringify(body))
}

export function page(response, title, body, script) {
  response.writeHead(200, { 'content-type': 'text/html; charset=utf-8' })
  response.end(`<!doctype html><html lang="en"><meta charset="utf-8"><title>${title}</title>
<link rel="icon" href="data:,">
<style>
  body { font: 16px/1.5 system-ui, sans-serif; max-width: 46rem; margin: 2rem auto; padding: 0 1rem }
  li, tr { margin: .4rem 0 } button, input, select { font: inherit; padding: .3rem .6rem }
  td, th { padding: .3rem .8rem .3rem 0; text-align: left }
  .overlay { position: fixed; inset: 0; background: #fffc; display: grid; place-items: center }
</style>
<body>${body}
<script>
async function api(path, body) {
  const response = await fetch('/api/' + path, body && { method: 'POST', body: JSON.stringify(body) })
  const data = await response.json()
  if (!response.ok) throw Object.assign(new Error(data.error), { status: response.status })
  return data
}
const $ = (id) => document.getElementById(id)
${script}
</script></body></html>`)
}

/** Routes look like { 'GET /api/things': (request, response, url) => … }. */
export function serve(routes, port) {
  const server = createServer(async (request, response) => {
    const url = new URL(request.url, 'http://localhost')
    const handler = routes[`${request.method} ${url.pathname}`]
    if (!handler) return json(response, 404, { error: 'Not found' })
    try {
      await handler(request, response, url)
    } catch (error) {
      console.error(error)
      if (!response.headersSent) json(response, 500, { error: error.message })
    }
  })
  return new Promise((resolve) => server.listen(port, '127.0.0.1', () => resolve(server)))
}
