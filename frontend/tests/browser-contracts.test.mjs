import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { AxiosError } from 'axios'
import { createServer } from 'vite'

let vite
let session
let api
let auth
let format
let clients
let projects
let money
const firstUser = {
  id: 'local-test-a', email: 'test-a@example.com', full_name: 'Test A',
  default_currency: 'USD', created_at: '2026-01-01T00:00:00Z',
}
const nextUser = { ...firstUser, id: 'local-test-b', email: 'test-b@example.com', full_name: 'Test B' }

before(async () => {
  vite = await createServer({ server: { middlewareMode: true, hmr: false, watch: null } })
  session = await vite.ssrLoadModule('/src/auth/session.ts')
  api = await vite.ssrLoadModule('/src/api/client.ts')
  auth = await vite.ssrLoadModule('/src/api/auth.ts')
  format = await vite.ssrLoadModule('/src/utils/format.ts')
  clients = await vite.ssrLoadModule('/src/api/clients.ts')
  projects = await vite.ssrLoadModule('/src/api/projects.ts')
  money = await vite.ssrLoadModule('/src/utils/money.ts')
})
after(async () => {
  session?.queryClient.clear()
  await vite?.close()
})

const response = (config, data, status = 200) => ({ config, data, status, statusText: '', headers: {} })
const serverError = (config, status, data) =>
  new AxiosError('Fixture error', 'ERR_BAD_RESPONSE', config, undefined, response(config, data, status))

test('login and registration unwrap the user without a /me round trip', async () => {
  api.default.defaults.adapter = async (config) => {
    assert.equal(config.withCredentials, true)
    assert.match(config.url, /^\/auth\/(login|register)$/)
    return response(config, { user: firstUser, message: 'Local only' })
  }
  const loginPayload = { email: firstUser.email, password: 'LocalFixtureOnly' }
  assert.deepEqual(await auth.authApi.login(loginPayload), firstUser)
  assert.deepEqual(await auth.authApi.register({ ...loginPayload, full_name: 'Test A' }), firstUser)
})

test('changing account or signing out drops prior finance query and mutation state', () => {
  session.replaceSession(firstUser)
  session.queryClient.setQueryData(['invoices'], ['synthetic invoice'])
  session.queryClient.getMutationCache().build(session.queryClient, { mutationKey: ['private'] })
  session.replaceSession(nextUser)
  assert.deepEqual(session.queryClient.getQueryData(session.AUTH_QUERY_KEY), nextUser)
  assert.equal(session.queryClient.getQueryData(['invoices']), undefined)
  assert.equal(session.queryClient.getMutationCache().getAll().length, 0)
  session.queryClient.setQueryData(['clients'], ['synthetic client'])
  session.replaceSession(null)
  assert.equal(session.queryClient.getQueryData(session.AUTH_QUERY_KEY), null)
  assert.equal(session.queryClient.getQueryData(['clients']), undefined)
})

test('an expired profile session clears cached records; a service error stays retryable', async () => {
  session.replaceSession(firstUser)
  session.queryClient.setQueryData(['payments'], ['synthetic payment'])
  api.default.defaults.adapter = async (config) => {
    throw serverError(config, 401, { detail: 'Sign in again' })
  }
  assert.equal(await auth.authApi.me(), null)
  assert.equal(session.queryClient.getQueryData(session.AUTH_QUERY_KEY), null)
  assert.equal(session.queryClient.getQueryData(['payments']), undefined)

  api.default.defaults.adapter = async (config) => {
    throw serverError(config, 503, { detail: 'Service temporarily unavailable' })
  }
  await assert.rejects(() => auth.authApi.me(), /Service temporarily unavailable/)
})

test('a delayed failure for a previous account does not discard a new session', async () => {
  session.replaceSession(firstUser)
  let rejectRequest
  const requestStarted = new Promise((started) => {
    api.default.defaults.adapter = (config) => new Promise((_, reject) => {
      rejectRequest = () => reject(serverError(config, 401, { detail: 'Session ended' }))
      started()
    })
  })
  const request = api.default.get('/invoices')
  const rejected = assert.rejects(request, /Session ended/)
  await requestStarted
  session.replaceSession(nextUser)
  rejectRequest()
  await rejected
  assert.deepEqual(session.queryClient.getQueryData(session.AUTH_QUERY_KEY), nextUser)
})

test('client contact and project dates use the server contract; failures are not empty success', async () => {
  api.default.defaults.adapter = async (config) => {
    const body = JSON.parse(config.data)
    if (config.url.startsWith('/clients/')) assert.deepEqual(body, {
      name: 'Synthetic client', email: 'test-a@example.com', phone: null,
    })
    if (config.url.startsWith('/projects/')) assert.deepEqual(body, {
      name: 'Synthetic project', start_date: null, end_date: '2026-03-01', estimated_remaining_costs: '40.00',
    })
    return response(config, body)
  }
  await clients.clientsApi.update('local-client', { name: 'Synthetic client', email: 'test-a@example.com', phone: null })
  await projects.projectsApi.update('local-project', {
    name: 'Synthetic project', start_date: null, end_date: '2026-03-01', estimated_remaining_costs: '40.00',
  })
  api.default.defaults.adapter = async (config) => {
    throw serverError(config, 422, { error: { message: 'Invalid input', details: [
      { loc: ['body', 'end_date'], msg: 'Value error, check date order' },
    ] } })
  }
  await assert.rejects(() => projects.projectsApi.list(), /end_date: check date order/)
})

test('civil dates preserve the selected day and use device date for defaults', () => {
  const original = process.env.TZ
  try {
    process.env.TZ = 'America/Los_Angeles'
    assert.match(format.formatDate('2026-02-01'), /01 Feb 2026/)
    assert.equal(format.localDateInputValue(new Date('2026-02-01T02:30:00Z')), '2026-01-31')
    process.env.TZ = 'Asia/Kolkata'
    assert.match(format.formatDate('2026-02-01'), /01 Feb 2026/)
    assert.equal(format.localDateInputValue(new Date('2026-01-31T21:30:00Z')), '2026-02-01')
  } finally {
    if (original === undefined) delete process.env.TZ
    else process.env.TZ = original
  }
})

test('money input and invoice line math preserve paise without binary rounding', () => {
  assert.equal(money.minorUnits('0.10'), 10n)
  assert.equal(money.minorUnits('999999999999.99'), 99_999_999_999_999n)
  assert.equal(money.minorUnits('0.004'), null)
  assert.equal(money.minorUnits('1000000000000.00'), null)
  assert.equal(money.decimalMoney(10n + 20n), '0.30')
  assert.equal(money.decimalMoney(-1n), '-0.01')
  assert.equal(money.invoiceLineMinor('0.50', '0.01'), 1n)
  assert.equal(money.invoiceLineMinor('1.23', '4.56'), 561n)
})
