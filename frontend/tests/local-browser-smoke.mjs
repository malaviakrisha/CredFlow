import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer as viteServer, preview as vitePreview } from 'vite'
import { createServer } from 'node:http'
import { once } from 'node:events'

const root = fileURLToPath(new URL('..', import.meta.url))
const browserPort = Number(process.env.CREDFLOW_BROWSER_PORT || '4181')
const now = '2026-01-01T00:00:00Z'
const previewDir = process.env.CREDFLOW_PREVIEW_DIR
const months = ['2026-07', '2026-08', '2026-09', '2026-10', '2026-11', '2026-12']
const received = [2400, 1650, 3300, 2600, 4200, 2840.65]
const costs = [1050, 1850, 950, 640, 1170, 1060]
const sum = (values) => values.reduce((acc, value) => acc + value, 0)
const receiptTotal = sum(received)
const paid = () => 6710.50 + Number(expense.paid_total)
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
    if (path === '/analytics/overview') return reply({
      currency: 'USD', total_cash_received: receiptTotal.toFixed(2), total_costs_paid: paid().toFixed(2),
      outstanding_receivables: '3850.00', disputed_receivables: '0.00', net_cash_flow: (receiptTotal - paid()).toFixed(2),
      projects: [
        { project_id: project.id, project_name: 'Studio North rebrand', client_name: 'Studio North', net_cash_flow: '2860.00', estimated_profit_margin_percent: '48.2' },
        { project_id: 'demo-bright', project_name: 'Brightside launch', client_name: 'Brightside Co.', net_cash_flow: '1580.00', estimated_profit_margin_percent: '35.5' },
      ],
    })
    if (path === '/analytics/cash-flow') return reply({
      entries: months.map((period, i) => ({ period, cash_received: received[i].toFixed(2), costs_paid: costs[i].toFixed(2), net_flow: (received[i] - costs[i]).toFixed(2), is_partial: i === 5 })),
      total_cash_received: receiptTotal.toFixed(2), total_costs_paid: sum(costs).toFixed(2),
      net_cash_flow: (receiptTotal - sum(costs)).toFixed(2), currency: 'USD', period_start: '2026-07-01', as_of_date: '2026-12-17',
    })
    if (path === '/analytics/forecast') return reply({
      target_period: '2026-12', predicted_receipts: '3366.67', variability_low: '2711.78', variability_high: '4021.56',
      as_of_date: '2026-12-17', coverage_start_period: '2026-07', required_periods: months.slice(2, 5),
      method: 'mean_of_three_completed_months', history_months_used: 3, has_sufficient_data: true,
      message: 'Estimate based on receipts in the three most recent completed months.', currency: 'USD',
      monthly_history: months.slice(2, 5).map((period, i) => ({ period, amount: received[i + 2].toFixed(2) })),
    })
    if (path === '/analytics/insights') return reply({
      insights: [{ id: 'demo-insight', category: 'overdue_invoices', severity: 'warning', title: 'One invoice is overdue', message: '$950.00 is past its due date.', action_suggestion: 'Review the invoice before following up with the client.' }],
      total_insights: 1, critical_count: 0, warning_count: 1, currency: 'USD', as_of_date: '2026-12-17',
    })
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
  const viteOptions = { root, configFile: root + '/vite.config.ts' }
  const address = { host: '127.0.0.1', port: browserPort, strictPort: true }
  if (process.env.CREDFLOW_PRODUCTION_PREVIEW === '1') {
    // Requires a local build and exercises the actual production bundles.
    vite = await vitePreview({ ...viteOptions, preview: address })
  } else {
    vite = await viteServer({ ...viteOptions, server: address })
    await vite.listen()
  }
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
  const viewport = (width, height, mobile = false) => cdp('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile })
  const noOverflow = () => evaluate('document.documentElement.scrollWidth <= innerWidth')
  async function screenshot(name) {
    if (!previewDir) return
    await evaluate('document.fonts.ready.then(() => Promise.allSettled(document.getAnimations().filter(a => Number.isFinite(a.effect.getComputedTiming().endTime)).map(a => a.finished))).then(() => true)')
    const { data } = await cdp('Page.captureScreenshot', { format: 'png', fromSurface: true })
    await writeFile(join(previewDir, name), Buffer.from(data, 'base64'))
  }
  await viewport(1440, 1030)
  await cdp('Page.navigate', { url: 'http://127.0.0.1:' + browserPort + '/login' })
  try { await domText('Welcome back') } catch (error) {
    const state = await evaluate('({ url: location.href, title: document.title, text: document.body.innerText.slice(0, 120) })')
    throw new Error('Local login screen did not load: ' + JSON.stringify(state), { cause: error })
  }
  assert.equal(await evaluate("document.querySelector('label[for=login-email]').control.name"), 'email')
  assert(await noOverflow(), 'desktop sign-in must not horizontally overflow')
  await screenshot('CredFlow-Sign-In.png')
  await input('email', 'test@example.com')
  await input('password', 'Synthetic-Fake-Password')
  await button('form button[type=submit]')
  await domText('Local Browser User')
  await domText('All-time totals in USD.')
  await domText('$3,366.67')
  await domText('One invoice is overdue')
  await waitFor(() => evaluate("!!document.querySelector('.cf-chart svg.recharts-surface')"), 'real SVG cash-flow chart')
  assert(await noOverflow(), 'desktop dashboard must not horizontally overflow')
  await screenshot('CredFlow-Dashboard-Desktop.png')
  await evaluate("document.querySelector('.cf-chart-details summary').focus()")
  assert.equal(await evaluate("document.activeElement.tagName"), 'SUMMARY')
  await cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Enter', code: 'Enter', text: '\r', unmodifiedText: '\r', windowsVirtualKeyCode: 13 })
  await cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 })
  await waitFor(() => evaluate("document.querySelector('.cf-chart-details').open && document.querySelector('.cf-chart-details tfoot').innerText.includes('$10,270.65')"), 'exact monthly data table')
  await button('.cf-chart-details summary')

  await viewport(390, 1040, true)
  await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] })
  await waitFor(() => evaluate("!!document.querySelector('button[aria-label=\"Open navigation\"]')"), 'mobile navigation trigger')
  assert(await noOverflow(), 'mobile dashboard must not horizontally overflow')
  assert.equal(await evaluate("getComputedStyle(document.querySelector('.cf-thread-motion')).animationName"), 'none')
  await screenshot('CredFlow-Dashboard-Mobile.png')
  await evaluate("document.querySelector('button[aria-label=\"Open navigation\"]').focus()")
  await button('button[aria-label="Open navigation"]')
  await waitFor(() => evaluate("document.querySelector('.cf-drawer').open"), 'native mobile navigation modal')
  await cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 })
  await waitFor(() => evaluate("!document.querySelector('.cf-drawer').open && document.activeElement.getAttribute('aria-label') === 'Open navigation'"), 'Escape closes navigation and restores focus')
  await cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 })
  await button('button[aria-label="Open navigation"]')
  await button('.cf-drawer a[href="/clients"]')
  await waitFor(() => evaluate("location.pathname === '/clients' && !document.querySelector('.cf-drawer').open && document.activeElement.id === 'workspace-content'"), 'mobile route and focus transfer')
  await viewport(1440, 1030)
  await waitFor(() => evaluate("!!document.querySelector('.cf-desktop-rail')"), 'desktop navigation restoration')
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
  await waitFor(() => evaluate("Array.from(document.querySelectorAll('.cf-money-metric')).some(card => card.innerText.includes('Costs Paid') && card.innerText.includes('$6,750.50'))"), 'updated dashboard Costs Paid')

  failClientRead = true
  await cdp('Page.navigate', { url: 'http://127.0.0.1:' + browserPort + '/clients' })
  await domText('Synthetic unavailable clients')
  assert.equal(await evaluate("document.body.innerText.includes('No clients found')"), false)
  failClientRead = false
  await evaluate("Array.from(document.querySelectorAll('button')).find(el => el.textContent.trim() === 'Try again').click()")
  await domText('updated@example.com')
  await evaluate("Array.from(document.querySelectorAll('button')).find(el => el.textContent.trim() === 'Sign out').click()")
  await domText('Sign in to your finance workspace.')
  await viewport(390, 844, true)
  await waitFor(() => evaluate("innerWidth === 390 && matchMedia('(max-width: 810px)').matches"), '390px sign-in breakpoint')
  await evaluate("window.scrollTo(0, 0); true")
  await screenshot('CredFlow-Sign-In-Mobile.png')
  assert(await noOverflow(), 'mobile sign-in must not horizontally overflow')
  const authBounds = await evaluate("({ bottom: document.querySelector('form button[type=submit]').getBoundingClientRect().bottom, height: innerHeight })")
  assert(authBounds.bottom <= authBounds.height, 'sign-in CTA must be visible at 390x844: ' + JSON.stringify(authBounds))
  await viewport(320, 740, true)
  await waitFor(() => evaluate("innerWidth === 320"), '320px sign-in breakpoint')
  assert(await noOverflow(), '320px sign-in must not horizontally overflow')
  await link('/register')
  await domText('Create your account')
  assert(await noOverflow(), '320px sign-up must not horizontally overflow')
  assert.equal(await evaluate("document.querySelector('label[for=register-currency]').control.value"), 'INR')
  console.log('Chromium entry smoke passed: proxied session login/account currency/logout, client edit + retry, project date clear/remaining costs + margin, expense paid_date and refreshed dashboard Costs Paid, desktop/mobile chart and exact table, reduced motion, mobile keyboard navigation and focus, and compact account forms.')
} finally {
  socket?.close()
  if (browser && browser.exitCode === null) {
    browser.kill()
    await Promise.race([once(browser, 'exit'), sleep(1500)])
  }
  if (vite?.close) await vite.close()
  else if (vite?.httpServer) await new Promise(resolve => vite.httpServer.close(resolve))
  await new Promise((resolve) => fixture.close(resolve))
  await rm(dir, { recursive: true, force: true, maxRetries: 3 })
}
