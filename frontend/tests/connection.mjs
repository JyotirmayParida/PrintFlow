import assert from 'node:assert/strict'
export async function connection(page, origin, target) {
  const path = '/api/v1/health'
  const direct = await fetch(target + path)
  const proxy = await fetch(origin + path)
  assert.equal(direct.status, 200)
  assert.equal(proxy.status, 200)
  const health = await direct.json()
  assert.deepEqual(await proxy.json(), health)
  assert.equal(health.status, 'healthy')
  console.log('Direct and proxy 200, matching health', health)

  await page.setViewportSize({ width: 1280, height: 840 })
  page.setDefaultTimeout(45000)
  const errors = []
  let disconnecting = false
  page.on('pageerror', (error) => errors.push(error.name))
  page.on('console', (msg) => {
    if (msg.type() !== 'error') return
    if (disconnecting && msg.text().includes('ERR_INTERNET_DISCONNECTED')) {
      console.log('Expected disconnected request error')
    } else errors.push(msg.text().split('http')[0].slice(0, 100))
  })

  const status = (text) => page.getByRole('status').filter({ hasText: text }).waitFor()
  const button = page.getByRole('button', { name: /Refresh connection|Retry connection|Checking/ })
  const [response] = await Promise.all([
    page.waitForResponse(origin + path),
    page.goto(origin + '/operator/status'),
  ])

  assert.deepEqual(await response.json(), health)
  await status('Connected')
  await page.getByText(health.version, { exact: true }).waitFor()
  await page.evaluate(() => globalThis.document.fonts.ready)
  await page.screenshot({ path: 'test-results/desktop.png' })
  console.log('Live UI version and status passed')

  await page.setViewportSize({ width: 360, height: 800 })
  assert.ok(
    await page.evaluate(
      () => globalThis.document.documentElement.scrollWidth <= globalThis.innerWidth,
    ),
  )
  await page.screenshot({ path: 'test-results/mobile.png' })
  const success = page.getByText('Last successful check').locator('..').locator('dd')
  const before = await success.innerText()
  assert.notEqual(before,'—')
  disconnecting = true
  await page.route(origin + path, (route) => route.abort('internetdisconnected'), { times: 1 })
  await button.click()
  await status('Unavailable')
  assert.equal(await success.innerText(),before)
  assert.notEqual(await page.getByText('Last attempt').locator('..').locator('dd').innerText(),'—')
  disconnecting = false
  await page.getByRole('button', { name: 'Retry connection' }).click()
  await status('Connected')
  console.log('Mobile width, disconnected request and live retry passed')

  await page.route(origin + path, (route) => route.fulfill({ json: { status: 'healthy' } }), {
    times: 1,
  })
  await button.click()
  await status('Unavailable')
  await page.route(origin + path, () => {}, { times: 1 })
  await button.click()
  await status('Checking')
  assert.ok(await button.isDisabled())
  await page.getByText(/request timed out/).waitFor()
  await button.click()
  await status('Connected')
  assert.deepEqual(errors, [])
  console.log(
    'Invalid response, loading, timeout and recovery passed. No unexpected console errors.',
  )
}
