import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer as viteServer } from 'vite'
import { createServer } from 'node:http'
import { once } from 'node:events'

const root = fileURLToPath(new URL('..', import.meta.url))
const browserPort = Number(process.env.CREDFLOW_BROWSER_PORT || '4181')
const now = '2026-01-01T00:00:00Z'
const user = { id: 'synthetic-user', email: 'test@example.com', full_name: 'Local Browser User', default_currency: 'USD', created_at: now }
let client = { id: 'synthetic-client', user_id: user.id, name: 'Synthetic Client', email: 'old@example.com', phone: '123', billing_address: null, is_archived: false, active_projects_count: 1, outstanding_balance: '5.00', currency: 'USD', created_at: now, updated_at: now }
let project = { id: 'synthetic-project', user_id: user.id, client_id: client.id, client_name: client.name, name: 'Synthetic Project', description: null, status: 'active', contract_value: '100.00', estimated_remaining_costs: '10.00', currency: 'USD', start_date: '2026-02-01', end_date: '2026-03-01', created_at: now, updated_at: now }
let expense = { id: 'synthetic-expense', user_id: user.id, vendor_name: 'Synthetic Vendor', category: 'other', description: null, total_amount: '40.00', paid_total: '9.50', amount_remaining: '30.50', derived_status: 'PARTIALLY_PAID', status: 'active', incurred_date: '2026-01-01', currency: 'USD', created_at: now }
let clientWritten, projectWritten, expensePaymentWritten, failClientRead = false
const fixture = createServer(async (req, res) => {
  const path = new URL(req.url, 'http://127.0.0.1').pathname.replace('/api/v1','')
  const reply = (data, status = 200, headers = {}) => {
    res.writeHead(status, { 'content-type': 'application/json', ...headers })
    res.end(JSON.stringify(data))
  }
  try {
    if (path === '/auth/login') return reply({ user, message: 'Synthetic fixture' }, 200, { 'set-cookie': 'credflow_smoke=1; HttpOnly; Path=/; SameSite=Lax' })
    if (path === '/auth/logout') return reply({ success: true }, 200, { 'set-cookie': 'credflow_smoke=; HttpOnly; Path=/; Max-Age=0' })
    if (!req.headers.cookie?.includes('credflow_smoke=1')) return reply({detail:'Sign in'}, 401)
    if (path === '/auth/me') return reply(user)
    if (path === '/clients') return failClientRead ? reply({ detail: 'Synthetic unavailable clients' }, 503) : reply([client])
    if (path === '/projects') return reply([project])
    if (path === '/expenses') return reply([expense])
    if (req.method === 'POST' && path === '/expenses/synthetic-expense/payments') {
      let raw = ''
      for await (const data of req) raw += data
      const body = JSON.parse(raw)
      if (!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(body.paid_date) || 'payment_date' in body || body.amount !== '30.50' || !body.idempotency_key) {
        return reply({ detail: 'Invalid synthetic disbursement contract' }, 422)
      }
      expensePaymentWritten = body
      expense = { ...expense, paid_total: '40.00', amount_remaining: '0.00', derived_status: 'PAID' }
      return reply({ amount: body.amount, paid_date: body.paid_date }, 201)
    }
    if (path === '/projects/synthetic-project/profitability') {
      const estimated_profit = 80 - Number(project.estimated_remaining_costs)
      return reply({ ...project, total_invoiced: '15.00', total_received: '10.00', outstanding_invoices: '5.00', costs_incurred: '20.00', costs_paid: '9.50', net_cash_flow: '0.50', estimated_total_profit: estimated_profit.toFixed(2), estimated_profit_margin_percent: estimated_profit.toFixed(2) })
    }
    if (req.method === 'PATCH') {
      let raw = ''
      for await (const data of req) raw += data
      const body = JSON.parse(raw)
      if (path === '/clients/synthetic-client') {
        clientWritten = body
        client = { ...client, ...body }
        return reply(client)
      }
      if (path === '/projects/synthetic-project') {
        projectWritten = body
        project = { ...project, ...body }
        return reply(project)
      }
    }
    if (path === '/analytics/overview') return reply({ currency: 'USD', total_cash_received: '10.00', total_costs_paid: expense.paid_total, outstanding_receivables: '5.00', net_cash_flow: (10 - Number(expense.paid_total)).toFixed(2), projects: [] })
    return reply({ detail: 'Not part of the synthetic test' }, 404)
  } catch (error) {
    return reply({ detail: error.message }, 500)
  }
})
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
async function waitFor(fn, label) {
  const end = Date.now() + 12_000
  let last
  while (Date.now() < end) {
    try { const value = await fn(); if (value) return value } catch (error) { last = error }
    await sleep(120)
  }
  throw new Error('Timed out: ' + label + (last ? ': ' + last.message : ''))
}

const dir = await mkdtemp(join(tmpdir(), 'credflow-chromium-'))
let browser, vite, socket
try {
  fixture.listen(0, '127.0.0.1')
  await once(fixture, 'listening')
  process.env.VITE_API_BASE_URL = '/api/v1'
  process.env.DEV_API_PROXY_TARGET = 'http://127.0.0.1:' + fixture.address().port
  vite = await viteServer({ root, configFile: root + '/vite.config.ts', server: { host: '127.0.0.1', port: browserPort, strictPort: true } })
  await vite.listen()
  browser = spawn(process.env.CHROMIUM_BIN || 'chromium', [
    '--headless', '--no-first-run', '--disable-dev-shm-usage',
    ...(process.env.CREDFLOW_CHROME_NO_SANDBOX === '1' ? ['--no-sandbox'] : []),
    '--disable-background-networking', '--disable-component-update', '--disable-default-apps', '--disable-sync',
    '--no-proxy-server', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1',
    '--no-default-browser-check', '--remote-debugging-port=0', '--remote-debugging-address=127.0.0.1', '--user-data-dir=' + dir,
    'about:blank',
  ], { stdio: 'ignore' })
  const info = await waitFor(() => readFile(join(dir, 'DevToolsActivePort'), 'utf8'), 'Chromium debugger')
  const port = info.split('\n')[0]
  const tabs = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()
  socket = new WebSocket(tabs.find((tab) => tab.type === 'page').webSocketDebuggerUrl)
  await once(socket, 'open')
  let serial = 0
  const pending = new Map()
  socket.addEventListener('message', (message) => {
    const { id, result, error } = JSON.parse(message.data)
    const callback = pending.get(id)
    if (!callback) return
    pending.delete(id)
    if (error) callback.reject(new Error(error.message))
    else callback.resolve(result)
  })
  const cdp = (method, params) => new Promise((resolve, reject) => {
    const id = ++serial
    pending.set(id, { resolve, reject })
    socket.send(JSON.stringify({ id, method, params }))
  })
  const evaluate = async (expression) => {
    const response = await cdp('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
    if (response.exceptionDetails) throw Error(response.exceptionDetails.exception?.description || response.exceptionDetails.text)
    return response.result.value
  }
  const domText = (fragment) => waitFor(() => evaluate('document.body.innerText.includes(' + JSON.stringify(fragment) + ')'), fragment)
  const input = (name, value) => evaluate(`(() => { const el = document.querySelector(${JSON.stringify('input[name="' + name + '"]')}); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, ${JSON.stringify(value)}); el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); return true; })()`)
  const button = (selector) => evaluate(`(() => { const el = document.querySelector(${JSON.stringify(selector)}); el.click(); return true; })()`)
  const link = (href) => button('a[href="' + href + '"]')
  await cdp('Page.navigate', { url: 'http://127.0.0.1:' + browserPort + '/login' })
  try { await domText('Welcome back') } catch (error) {
    const state = await evaluate('({ url: location.href, title: document.title, text: document.body.innerText.slice(0, 120) })')
    throw new Error('Local login screen did not load: ' + JSON.stringify(state), { cause: error })
  }
  await input('email', 'test@example.com')
  await input('password', 'Synthetic-Fake-Password')
  await button('form button[type=submit]')
  await domText('Local Browser User')
  await domText('All-time totals in USD.')
  await link('/clients')
  await domText('old@example.com')
  await button('button[aria-label="Edit client Synthetic Client"]')
  await input('email', 'updated@example.com')
  await input('phone', '')
  await button('form button[type=submit]')
  await domText('updated@example.com')
  assert.equal(clientWritten.email, 'updated@example.com')
  assert.equal(clientWritten.phone, null)
  await link('/projects')
  await domText('Synthetic Project')
  await button('button[aria-label="Edit project Synthetic Project"]')
  await domText('The client cannot be changed')
  await input('start_date', '')
  await input('estimated_remaining_costs', '30.00')
  await button('form button[type=submit]')
  await waitFor(() => projectWritten, 'project PATCH')
  assert.equal(projectWritten.start_date, null)
  assert(!('client_id' in projectWritten))
  assert(!('currency' in projectWritten))
  await link('/projects/synthetic-project')
  await domText('50.00%')
  await domText('Estimated Remaining Costs')
  await link('/expenses')
  await domText('Synthetic Vendor')
  await domText('$30.50')
  await domText('$9.50')
  await evaluate("Array.from(document.querySelectorAll('tbody button')).find(el => el.textContent.trim() === 'Disburse Cash').click()")
  await domText('Outstanding Balance:')
  const expenseDay = await evaluate("document.querySelector('form input[type=date]').value")
  await button('form button[type=submit]')
  await waitFor(() => expensePaymentWritten, 'synthetic expense disbursement')
  assert.equal(expensePaymentWritten.paid_date, expenseDay)
  await waitFor(() => evaluate("!document.body.innerText.includes('Record Outgoing Cash Disbursement') && document.body.innerText.includes('$0.00')"), 'updated expense balance')
  await link('/dashboard')
  await waitFor(() => evaluate("Array.from(document.querySelectorAll('.card')).some(card => card.innerText.includes('Costs Paid') && card.innerText.includes('$40.00'))"), 'updated dashboard Costs Paid')

  failClientRead = true
  await cdp('Page.navigate', { url: 'http://127.0.0.1:' + browserPort + '/clients' })
  await domText('Synthetic unavailable clients')
  assert.equal(await evaluate("document.body.innerText.includes('No clients found')"), false)
  failClientRead = false
  await evaluate("Array.from(document.querySelectorAll('button')).find(el => el.textContent.trim() === 'Try again').click()")
  await domText('updated@example.com')
  await evaluate("Array.from(document.querySelectorAll('button')).find(el => el.textContent.trim() === 'Sign out').click()")
  await domText('Sign in to your account')
  console.log('Chromium entry smoke passed: proxied session login/account currency/logout, client edit + retry, project date clear/remaining costs + margin, expense paid_date and refreshed dashboard Costs Paid.')
} finally {
  socket?.close()
  if (browser && browser.exitCode === null) {
    browser.kill()
    await Promise.race([once(browser, 'exit'), sleep(1500)])
  }
  await vite?.close()
  await new Promise((resolve) => fixture.close(resolve))
  await rm(dir, { recursive: true, force: true, maxRetries: 3 })
}
