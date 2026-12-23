// Demo app 2: a loan desk. Its faults are the held-out test set, so nothing is tuned on them.
import { json, page, readBody, serve, sleep } from './server.mjs'

const applications = [
  { id: 1, name: 'Asha Rao', amount: 900000, income: 35000, emi: 10000, score: 742, status: 'Pending' },
  { id: 2, name: 'Imran Shaikh', amount: 2500000, income: 60000, emi: 20000, score: 655, status: 'Pending' },
  { id: 3, name: 'Meera Nair', amount: 400000, income: 48000, emi: 0, score: 790, status: 'Approved' },
]

export function startLoans(port, on) {
  const rows = applications.map((row) => ({ ...row }))
  let requests = 0
  let decisions = 0
  let server

  const routes = {
    'GET /': (_request, response) => page(response, 'Loan Desk', deskPage(on), deskScript(on)),

    'POST /api/login': async (_request, response) => {
      if (on('identity-rate-limit')) {
        return json(response, 429, { error: 'Rate limit exceeded for tenant "ci" at the identity sandbox. Try again in 60 minutes.' })
      }
      json(response, 200, { name: 'Analyst' })
    },

    'GET /api/applications': async (_request, response, url) => {
      if (on('slow-queue')) await sleep(2700)
      if (on('no-seed-data')) return json(response, 200, { items: [], notice: 'Seed data not found for environment "ci". Run db:seed first.' })
      const status = url.searchParams.get('status')
      const visible = status && !on('filter-ignored') ? rows.filter((row) => row.status === status) : rows
      json(response, 200, { items: visible.map((row) => (on('score-missing') ? { ...row, score: null } : row)) })
    },

    'POST /api/eligibility': async (request, response) => {
      const { id } = await readBody(request)
      if (on('rates-service-down')) return json(response, 503, { error: 'rates-service.ci.internal is not reachable (upstream connect timeout)' })
      await sleep(on('slow-calculation') ? 4000 : 150)
      const { income, emi } = rows.find((row) => row.id === id)
      const multiple = on('policy-multiple') ? 40 : 48
      const free = on('emi-ignored') ? income : income - emi
      json(response, 200, { income, emi, multiple, amount: free * multiple })
    },

    'POST /api/decisions': async (request, response) => {
      const { id, decision, reason } = await readBody(request)
      decisions += 1
      if (on('reject-crash') && decision === 'Rejected') {
        return json(response, 500, { error: 'null value in column "reason_code" violates not-null constraint' })
      }
      if (on('slow-first-decision') && decisions === 1) await sleep(2500)
      if (decision === 'Rejected' && !reason) return json(response, 422, { error: 'A reason is required' })
      const row = rows.find((item) => item.id === id)
      row.status = on('decision-swapped') && decision === 'Approved' ? 'Rejected' : decision
      json(response, 200, row)
    },

    // Puts the data back between tests.
    'POST /api/reset': (_request, response) => {
      rows.forEach((row, index) => Object.assign(row, applications[index]))
      json(response, 200, { ok: true })
    },
  }

  if (on('crash-midway')) {
    for (const [route, handler] of Object.entries(routes)) {
      routes[route] = async (request, response, url) => {
        requests += 1
        if (requests > 9) {
          server.closeAllConnections()
          server.close()
          return
        }
        return handler(request, response, url)
      }
    }
  }
  return serve(routes, port).then((started) => (server = started))
}

const deskPage = (on) => `
<h1>Loan Desk</h1>
<button id="login">Sign in as analyst</button><p id="hello" role="status"></p>
<main id="desk" hidden>
  <h2>${on('queue-heading') ? 'Application queue' : 'Loan applications'}</h2>
  <label>Status <select id="filter"><option value="">All</option><option>Pending</option><option>Approved</option></select></label>
  <p id="notice"></p>
  <table><thead><tr><th>Applicant</th><th>Amount</th><th>Status</th></tr></thead><tbody id="rows"></tbody></table>
  <section id="details" hidden aria-labelledby="who">
    <h3 id="who"></h3><p id="facts"></p>
    <button id="check">Check eligibility</button><p id="eligible" role="status"></p>
    ${
      on('reason-list')
        ? '<label>Reason <select id="reason"><option value="">Choose…</option><option>Low income</option><option>Low score</option></select></label>'
        : '<label>Reason <input id="reason"></label>'
    }
    <button id="approve"${on('approve-waits-for-score') ? ' disabled' : ''}>Approve</button> <button id="reject">Reject</button>
    <p>Decision: <strong id="decision" data-testid="decision"></strong></p><p id="problem" role="alert"></p>
  </section>
</main>
<dialog id="confirm"><p>Approve this loan?</p><button id="yes">Confirm approval</button></dialog>`

const deskScript = (on) => `
let current
const rupees = (n) => '₹' + n.toLocaleString('en-IN')

$('login').onclick = async () => {
  try {
    const user = await api('login', {})
    $('hello').textContent = 'Signed in as ' + user.name
    $('desk').hidden = false
    load()
  } catch (error) { $('hello').textContent = 'Sign-in failed: ' + error.message }
}
$('filter').onchange = () => load()
async function load() {
  $('notice').textContent = 'Loading applications…'
  const status = $('filter').value
  const { items, notice } = await api('applications' + (status ? '?status=' + status : ''))
  if (notice) console.warn(notice)
  $('notice').textContent = items.length + ' applications'
  $('rows').replaceChildren(...items.map((row) => {
    const line = document.createElement('tr')
    const name = document.createElement('td')
    const open = document.createElement('button')
    open.textContent = row.name
    open.onclick = () => show(row)
    name.append(open)
    line.append(name)
    for (const text of [rupees(row.amount), row.status]) line.insertCell().textContent = text
    return line
  }))
}
function show(row) {
  current = row
  $('details').hidden = false
  $('who').textContent = row.name
  ${on('score-missing') ? "$('facts').textContent = 'Score ' + row.score.toFixed(0)" : ''}
  $('facts').textContent = 'Income ' + rupees(row.income) + ' · Existing EMI ' + rupees(row.emi) + ' · Score ' + row.score
  $('decision').textContent = row.status
  ${on('approve-waits-for-score') ? "setTimeout(() => { $('approve').disabled = false }, 2600)" : ''}
  ${
    on('loading-overlay')
      ? `const overlay = document.createElement('div'); overlay.className = 'overlay'; overlay.textContent = 'Refreshing scores…'
  document.body.append(overlay); setTimeout(() => overlay.remove(), 2600)`
      : ''
  }
}
$('check').onclick = async () => {
  $('eligible').textContent = 'Calculating…'
  try {
    const { income, emi, multiple, amount } = await api('eligibility', { id: current.id })
    const shown = ${on('lakh-format') ? "'₹' + amount / 100000 + ' lakh'" : 'rupees(amount)'}
    $('eligible').textContent = 'Eligible up to ' + shown + ' (income ' + rupees(income) + ' minus EMI ' + rupees(emi) + ', times ' + multiple + ')'
  } catch (error) { $('eligible').textContent = 'Eligibility is unavailable: ' + error.message }
}
async function decide(decision) {
  try {
    const row = await api('decisions', { id: current.id, decision, reason: $('reason').value })
    $('decision').textContent = row.status
  } catch (error) { $('problem').textContent = 'Not saved: ' + error.message }
}
$('approve').onclick = () => ${on('confirm-dialog') ? "$('confirm').showModal()" : "decide('Approved')"}
$('yes').onclick = () => { $('confirm').close(); decide('Approved') }
$('reject').onclick = () => decide('Rejected')`
