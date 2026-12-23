// Demo app 1: a small shop. `on('name')` is true when that fault is planted (see ../faults.mjs).
import { json, page, readBody, serve, sleep } from './server.mjs'

export function startShop(port, on) {
  const products = [
    { id: 1, name: 'Blue Mug', price: on('mug-price') ? 275 : 250 },
    { id: 2, name: 'Desk Lamp', price: 1200 },
    { id: 3, name: 'Notebook', price: 90 },
  ]
  let catalogueCalls = 0
  const databaseDown = (response) => json(response, 503, { error: 'database unavailable: connection pool timed out' })

  return serve(
    {
      'GET /': (_request, response) => page(response, 'Tiny Shop', shopPage(on), shopScript(on)),

      'POST /api/login': async (request, response) => {
        const { email } = await readBody(request)
        if (on('database-down')) return databaseDown(response)
        if (on('account-expired')) {
          return json(response, 403, { error: 'Test account password expired on 2026-12-20. Ask the platform team to renew it.' })
        }
        json(response, 200, { name: email.split('@')[0] })
      },

      'GET /api/products': async (_request, response, url) => {
        catalogueCalls += 1
        if (on('database-down')) return databaseDown(response)
        if (on('slow-catalogue') || (on('slow-first-catalogue') && catalogueCalls === 5)) await sleep(2600)
        const query = url.searchParams.get('q') ?? ''
        const visible = on('catalogue-off-by-one') ? products.slice(0, products.length - 1) : products
        json(response, 200, { items: visible.filter((product) => product.name.toLowerCase().includes(query.toLowerCase())) })
      },

      'POST /api/cart': async (_request, response) => {
        if (on('slow-cart')) await sleep(2400)
        json(response, 200, { ok: true })
      },

      'POST /api/orders': async (request, response) => {
        const order = await readBody(request)
        if (on('phone-required') && !order.phone) return json(response, 422, { error: 'Phone number is required for delivery' })
        if (on('payment-sandbox-down')) {
          return json(response, 502, { error: 'payment sandbox did not answer: connect ECONNREFUSED 10.0.4.12:8443' })
        }
        if (on('order-crash')) {
          const coupon = undefined
          return json(response, 200, { number: coupon.id })
        }
        if (on('slow-order')) await sleep(3000)
        json(response, 200, { number: 1001 })
      },
    },
    port,
  )
}

const shopPage = (on) => `
<h1>Tiny Shop</h1>
<form id="login"><label>Email <input id="email" type="email"></label> <button>Sign in</button></form>
<p id="hello" role="status"></p>
<main id="shop" hidden>
  <label>Search <input id="search" type="search"></label>
  <h2>Products</h2><ul id="products"></ul><p id="problem" role="alert"></p>
  <h2>Cart (<span id="count" data-testid="cart-count">0</span>)</h2>
  <ul id="cart"></ul><p>Total: <strong id="total">₹0</strong></p>
  ${on('phone-required') ? '<label>Phone number <input id="phone"></label>' : ''}
  <button id="order">Place order</button><p id="result" role="status"></p>
</main>`

const shopScript = (on) => `
const cart = new Map()
const rupees = (n) => '₹' + n.toLocaleString('en-IN')

$('login').onsubmit = async (event) => {
  event.preventDefault()
  try {
    const user = await api('login', { email: $('email').value })
    $('hello').textContent = 'Hello, ' + user.name
    $('shop').hidden = false
    load('')
  } catch (error) { $('hello').textContent = 'Sign-in failed: ' + error.message }
}
async function load(query) {
  try {
    const { items } = await api('products?q=' + encodeURIComponent(query))
    $('products').replaceChildren(...items.map((product) => {
      const row = document.createElement('li')
      row.append(product.name + ' ' + rupees(product.price) + ' ')
      const button = document.createElement('button')
      button.textContent = ${on('basket-label') ? "'Add to basket'" : "'Add to cart'"}
      button.onclick = () => add(product)
      row.append(button)
      return row
    }))
  } catch (error) { $('problem').textContent = 'Products are unavailable (' + error.status + ')' }
}
$('search').oninput = () => load($('search').value)
async function add(product) {
  await api('cart', { id: product.id })
  cart.set(product.id, { ...product, quantity: (cart.get(product.id)?.quantity ?? 0) + 1 })
  draw()
}
function draw() {
  const lines = [...cart.values()]
  $('count').textContent = lines.reduce((sum, line) => sum + line.quantity, 0)
  $('cart').replaceChildren(...lines.map((line) => {
    const row = document.createElement('li')
    row.textContent = line.name + ' × ' + line.quantity + ' at ' + rupees(line.price)
    return row
  }))
  $('total').textContent = rupees(lines.reduce((sum, line) => sum + line.price${on('quantity-ignored') ? '' : ' * line.quantity'}, 0))
}
$('order').onclick = async () => {
  ${on('order-button-broken') ? 'summary.total = $("total").textContent' : ''}
  try {
    const order = await api('orders', { lines: [...cart.keys()], phone: $('phone')?.value })
    $('result').textContent = ${on('order-wording') ? "'Thank you, your order ' + order.number + ' is confirmed'" : "'Order ' + order.number + ' placed'"}
  } catch (error) { $('result').textContent = 'Order failed: ' + error.message }
}`
