import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { resolve, join } from 'node:path'
import { spawn, execFileSync } from 'node:child_process'
import { once } from 'node:events'
import { chromium } from 'playwright-core'
import { createServer } from 'vite'

import { createServer as tcpServer } from 'node:net'
const times = {}
const now = () => performance.now()
const measure = (key, start) => { times[key] = Math.round(now() - start) }
const lan = process.argv.includes('--lan')
const origin = lan ? 'http://127.0.0.1:8765' : 'http://127.0.0.1:15173'
const target = 'http://127.0.0.1:18766'
const cwd = resolve('..')
const python = resolve(cwd, '.venv/Scripts/python.exe')
const env = {
  ...process.env,
  PRINTFLOW_ENVIRONMENT: 'test',
  PRINTFLOW_DATABASE_PATH: join(mkdtempSync(join(tmpdir(), 'PrintFlow-')), 'demo.db'),
  PRINTFLOW_CUSTOMER_ORIGIN: origin,
}
if (process.argv.includes('--queue')) env.PRINTFLOW_AGING_MS = '100'
if (process.argv.includes('--printer')) env.PRINTFLOW_STORAGE_BYTES = '1048576'
execFileSync(python, ['-m', 'alembic', 'upgrade', 'head'], { cwd, env })
// Wait for our own server to bind before sending any setup request.
const launcher = process.argv.includes('--launcher')
const startBackend = () =>
  spawn(
    launcher ? 'cmd.exe' : python,
    launcher
      ? ['/d', '/c', 'scripts\\start-lan.cmd', '--self-test', process.env.PRINTFLOW_TEST_IP]
      : lan
        ? [
            '-m',
            'backend.lan',
            '--self-test',
            ...(process.env.PRINTFLOW_TEST_IP ? [process.env.PRINTFLOW_TEST_IP] : []),
          ]
        : [
            '-m',
            'uvicorn',
            'backend.app.main:app',
            '--host',
            '127.0.0.1',
            '--port',
            '18766',
            '--no-proxy-headers',
            '--no-access-log',
          ],
    { cwd, env, windowsHide: true },
  )
const start = now()
let child = startBackend()
let interrupting = false
let server, browser
let customer = origin
child.stdout.on('data', (data) => {
  const found = data.toString().match(/Customer\s+(http:\/\/[0-9.]+:8765)/)
  if (found) customer = found[1]
})
try {
  await new Promise((ok, fail) => {
    const timer = setTimeout(() => fail(Error('Backend did not start')), 60000)
    child.once('exit', () => {
      clearTimeout(timer)
      fail(Error('Test backend exited'))
    })
    child.stderr.on('data', (data) => {
      if (data.toString().includes(lan ? 'Application startup complete' : 'Uvicorn running')) {
        clearTimeout(timer)
        ok()
      }
    })
  })
  measure('startup', start)
  if (!lan) {
    server = await createServer({
      cacheDir: process.argv.includes('--cold') ? join(env.PRINTFLOW_DATABASE_PATH + '.cache') : 'node_modules/.vite-access',
      server: {
        port: 15173,
        strictPort: true,
        proxy: { '/api': { target, ws: true, changeOrigin: false } },
      },
    })
    await server.listen()
    assert.equal(server.config.server.proxy['/api'].target, target)
  } else {
    assert.ok(customer !== origin)
    console.log('LAN origin', customer)
  }
  if (!lan) {
    const ready = now()
    const response = await fetch(origin + '/api/v1/ready')
    assert.equal(response.status, 200)
    measure('ready', ready)
    const assets = now()
    await Promise.all(['/src/main.tsx', '/src/style.css', '/src/ui.css'].map(async path => {
      const result = await fetch(origin + path)
      assert.equal(result.status, 200)
      await result.arrayBuffer()
    }))
    measure('assets', assets)
  }
  browser = await chromium.launch({ channel: 'chrome', headless: true })
  const errors = []
  const events = new Map()
  async function open(width = 1366) {
    const context = await browser.newContext({ viewport: { width, height: 768 } })
    const page = await context.newPage()
    events.set(page, [])
    page.on('websocket', (ws) => {
      if (ws.url().endsWith('/ws'))
        ws.on('framereceived', ({ payload }) => {
          const event = JSON.parse(payload)
          assert.deepEqual(Object.keys(event).sort(), ['id', 'revision', 'type', 'utc', 'v'])
          events.get(page).push(event.type)
        })
    })
    page.setDefaultTimeout(18000)
    page.on('response', async (r) => {
      const path = new URL(r.url()).pathname
      if (path.startsWith('/api/'))
        console.log(path, r.status(), r.status() === 403 ? (await r.json()).detail : '')
    })
    page.on('pageerror', (error) => errors.push(error.name))
    page.on('console', (msg) => {
      if (
        msg.type() === 'error' &&
        !(interrupting && /50[02]|WebSocket|ERR_CONNECTION/.test(msg.text())) &&
        !(
          /401|403/.test(msg.text()) ||
          (process.argv.includes('--connection') &&
            msg.text().includes('ERR_INTERNET_DISCONNECTED')) ||
          (process.argv.includes('--orders') && /422/.test(msg.text()))
        )
      )
        errors.push('console error ' + (msg.text().match(/\b\d{3}\b|ERR_\w+/)?.[0] || 'unknown'))
    })
    page.on('dialog', (dialog) => dialog.accept())
    return page
  }
  const snap = async (page, name, mask = []) => {
    assert.ok(
      await page.evaluate(
        () => globalThis.document.documentElement.scrollWidth <= globalThis.innerWidth,
      ),
    )
    await page.screenshot({
      path: 'test-results/phase-08.7/' + name + '.png',
      mask: [
        ...mask,
        page.locator('[data-private]'),
        page.getByAltText('Customer onboarding code'),
      ],
      maskColor: '#16364f',
      animations: 'disabled',
      fullPage: true,
    })
  }
  const op = await open()
  const click = (page, name) => page.getByRole('button', { name }).click()
  const pass = randomUUID()
  const navigation = now()
  await op.goto(origin)
  measure('navigation', navigation)
  const setup = now()
  await op.getByLabel('Shop name').waitFor()
  measure('setup', setup)
  await snap(op, 'setup')
  await op.getByLabel('Shop name').fill('Campus Print Desk')
  await op.locator('[name=username]').fill('demo.desk')
  await op.locator('[name=password]').fill(pass)
  await click(op, 'Create account')
  await op.getByRole('heading', { name: 'Operator sign in' }).waitFor()
  await snap(op, 'login')
  await op.locator('[name=username]').fill('demo.desk')
  await op.locator('[name=password]').fill(pass)
  const login = now()
  const identity = op.waitForResponse(r => r.url().endsWith('/operator/me') && r.ok())
  await click(op, 'Sign in')
  await identity
  measure('identity', login)
  const live = now()
  await op.getByText('Live',{exact:true}).waitFor()
  measure('socket', live)
  if (!process.argv.includes('--cold')) {
    await op.getByRole('link', { name: 'QR Manager' }).click()
    await click(op, 'Generate QR')
    const image = op.getByAltText('Customer onboarding code')
    await image.waitFor()
    await image.evaluate(img => img.decode())
    assert.ok(await image.evaluate(img => img.naturalWidth > 0 && img.clientWidth === img.clientHeight))
    await snap(op, 'qr', [image, op.getByText(/Signed in as/)])
    console.log('Setup, login and QR image passed')
    const link = op.getByText('Open customer link')
    const initial = await link.getAttribute('href')
    assert.ok(initial.startsWith(customer + '/join#'))
    if (lan) {
      const png = await op.request.get(origin + '/api/v1/operator/qr/image')
      const decoded = execFileSync(
        python,
        [
          '-c',
          'import sys,io,zxingcpp; from PIL import Image; print(zxingcpp.read_barcode(Image.open(io.BytesIO(sys.stdin.buffer.read()))).text)',
        ],
        { cwd, input: await png.body(), encoding: 'utf8' },
      )
      assert.ok(decoded.trim() === initial)
      console.log('Decoded QR matches Wi-Fi origin and credential')
    }
    const a = await open(360),
      b = await open()
    for (const page of [a, b]) {
      const landing = await page.goto(initial)
      if (lan) console.log('Landing response', landing?.status(), new URL(page.url()).origin)
      await page.getByText('Your ticket').waitFor()
      assert.ok(page.url() === customer + '/customer')
    }
    assert.ok((await a.locator('h1').innerText()) !== (await b.locator('h1').innerText()))
    if (lan) {
      const ticket = await a.locator('h1').innerText()
      await a.reload()
      await a.getByText('Your ticket').waitFor()
      assert.ok(ticket === (await a.locator('h1').innerText()))
      for (const path of ['/operator', '/docs', '/api/v1/operator/orders']) {
        assert.equal((await a.request.get(customer + path)).status(), 403)
      }
      assert.equal(
        (
          await a.request.post(customer + '/api/v1/customer/logout', {
            headers: { Origin: customer },
          })
        ).status(),
        403,
      )
      console.log('Session reload, operator denial, CSRF rejection passed')
    }
    await a.getByText('Live', { exact: true }).waitFor()
    await b.getByText('Live', { exact: true }).waitFor()
    await op.getByText('Live', { exact: true }).waitFor()
    await snap(a, 'ticket', [a.locator('h1')])
    await op.goto(origin + '/operator/orders')
    await op.getByText('Live', { exact: true }).waitFor()
    if (process.argv.includes('--stabilization')) {
      const { stabilization } = await import('./stabilization.mjs')
      await stabilization({op,a,b,click,origin})
    }
    if (process.argv.includes('--stress')) {
      const { stress } = await import('./stress.mjs')
      await stress({op,a,origin,snap})
    }
    if (process.argv.includes('--polish')) {
      const { polish } = await import('./polish.mjs')
      await polish({op, a, click, snap, origin})
    }
    if (process.argv.includes('--live')) {
      const { realtime } = await import('./realtime.mjs')
      await realtime({ op, a, b, click, snap, python, env, cwd, origin, events })
    }
    if (process.argv.includes('--queue')) {
      const { queue } = await import('./queue.mjs')
      await queue({ op, a, b, click, snap, python, env, cwd })
    }
    if (process.argv.includes('--orders')) {
      const { orders } = await import('./orders.mjs')
      await orders({ op, a, b, click, snap })
    }
    if (process.argv.includes('--printer')) {
      const { printer } = await import('./printer.mjs')
      await printer({ op, a, b, click, snap, python, env, cwd })
    }
    if (process.argv.includes('--connection')) {
      const { connection } = await import('./connection.mjs')
      await connection(op, origin, target)
      await op.setViewportSize({ width: 1366, height: 768 })
    }
    await op.goto(origin + '/operator/qr')
    await click(op, 'Rotate QR')
    await op.waitForFunction(
      (old) => globalThis.document.querySelector('section a[target]')?.href !== old,
      initial,
    )
    const third = await open()
    await third.goto(initial)
    await third.getByRole('alert').waitFor()
    await third.goto(await link.getAttribute('href'))
    await third.getByText('Your ticket').waitFor()
    await click(op, 'Revoke QR')
    await op.getByRole('button', { name: 'Generate QR' }).waitFor()
    if (process.argv.includes('--recovery')) {
      assert.ok(!lan)
      await a.locator('input[type=file]').setInputFiles(resolve('../reference/sample.pdf'))
      await click(a, 'Get quote')
      await click(a, 'Confirm order')
      await a.getByText('PENDING', { exact: true }).waitFor()
      await a.addInitScript(() => {
        const Native = globalThis.WebSocket
        globalThis.WebSocket = class extends Native {
          constructor(...args) {
            super(...args)
            if (this.url.endsWith('/customer/ws')) globalThis.liveChannel = this
          }
        }
      })
      await a.reload()
      await a.getByText('Live', { exact: true }).waitFor()
      await a.waitForTimeout(800)
      let gets = 0
      a.on('request', (r) => {
        if (r.url().includes('/customer/orders?')) gets++
      })
      await a.evaluate(() => {
        for (const revision of [500, 500, 499]) {
          const data = JSON.stringify({
            v: 1,
            id: revision.toString().padStart(32, '0'),
            type: 'queue.updated',
            revision,
            utc: new Date().toISOString(),
          })
          globalThis.liveChannel.dispatchEvent(new globalThis.MessageEvent('message', { data }))
        }
      })
      await a.waitForTimeout(900)
      assert.equal(gets, 1)
      interrupting = true
      const done = once(child, 'exit')
      execFileSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], {
        windowsHide: true,
        stdio: 'ignore',
      })
      await done
      await a.getByText('Polling', { exact: true }).waitFor()
      await a.waitForTimeout(5700)
      assert.ok(gets >= 2)
      execFileSync(python, [
        '-c',
        `import sqlite3,sys
with sqlite3.connect(sys.argv[1]) as db:
 db.execute("update print_jobs set expires_at=datetime('now','-1 second') where id=1")`,
        env.PRINTFLOW_DATABASE_PATH,
      ])
      child = startBackend()
      child.stderr.resume()
      await a.getByText('Live', { exact: true }).waitFor()
      await op.getByText('Live', { exact: true }).waitFor()
      interrupting = false
      await a.getByText('EXPIRED', { exact: true }).waitFor()
      assert.equal(await a.locator('article').count(), 1)
      await a.waitForTimeout(1200)
      const baseline = gets
      await a.waitForTimeout(5400)
      assert.equal(gets, baseline)
      execFileSync(python, [
        '-c',
        `import sqlite3,sys
with sqlite3.connect(sys.argv[1]) as db:
 db.execute("update customer_sessions set expires_at=datetime('now','-1 second') where id=2")`,
        env.PRINTFLOW_DATABASE_PATH,
      ])
      await b.waitForURL(customer + '/join')
      assert.equal(await b.locator('[data-private]').count(), 0)
      console.log(
        'Repeated and stale events coalesced, backend interruption, fallback, reconnect, stable polling stop and session expiry passed',
      )
    }
    await a.reload()
    await click(a, 'End session')
    await a.waitForURL(customer + '/join')
    await a.getByText('Join a print desk').waitFor()
    await a.setViewportSize({width:360,height:800})
    await snap(a, 'onboarding')
    await a.goto(customer + '/customer')
    await a.getByRole('alert').waitFor()
    if (process.argv.includes('--recovery')) {
      await op.goto(origin + '/operator')
      await click(op, 'Resume automatic')
      await op.getByText(/waiting .*Automatic/).waitFor()
      await click(op, 'Sign out')
      await click(op, 'Pause and sign out')
    } else await click(op, 'Sign out')
    await op.waitForURL(origin + '/operator/login')
    await op.goto(origin + '/operator')
    await op.waitForURL(origin + '/operator/login')
    if (errors.length) console.log(errors)
    console.log(
      'Separate tickets, mobile, rotation, old-code rejection, revocation, both logouts and protected routes passed. No unexpected console errors.',
    )
  }
  assert.deepEqual(errors, [])
} catch (error) {
  for (const p of browser?.contexts().flatMap((c) => c.pages()) || [])
    console.log(
      new URL(p.url()).pathname,
      await p
        .locator('button')
        .allTextContents()
        .catch(() => []),
    )
  console.error(
    error.stack
      ?.split('\n')
      .filter((l) => /stress.mjs:|polish.mjs:|stabilization.mjs:|realtime.mjs:|orders.mjs:|printer.mjs:|queue.mjs:|access.mjs:/.test(l))
      .slice(0, 2),
    error.name,
    error.message.split('\n')[0].replace(/#.*/, '#hidden'),
  )
  process.exitCode = 1
} finally {
  const teardown = now()
  await browser?.close()
  await server?.close()
  if (child.exitCode === null) {
    const done = once(child, 'exit')
    child.stdin.end()
    // The venv launcher may have a Python child. Stop only this test process tree.
    execFileSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], {
      windowsHide: true,
      stdio: 'ignore',
    })
    await done
  }
  if (!lan) {
    for (const port of [15173, 18766]) {
      const check = tcpServer()
      check.listen(port, '127.0.0.1')
      await once(check, 'listening')
      check.close()
      await once(check, 'close')
    }
  }
  measure('teardown', teardown)
  console.log('TIMING', JSON.stringify(times))
}
