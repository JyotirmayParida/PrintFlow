import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { dirname, join } from 'node:path'

export async function realtime({ op, a, b, click, snap, python, env, cwd, origin, events }) {
  const live = (p) => p.locator('.connection').filter({ hasText: /^Live$/ }).waitFor()
  const visit = async (slug) => {
    await op.goto(origin + '/operator' + slug)
    await live(op)
  }
  const resize = async (p, width, height) => {
    await p.setViewportSize({ width, height })
    await p.evaluate(() => globalThis.document.fonts.ready)
    assert.ok(
      await p.evaluate(
        () => globalThis.document.documentElement.scrollWidth <= globalThis.innerWidth,
      ),
      'overflow ' + width,
    )
  }
  const sizes = [
    [320, 568],
    [360, 800],
    [390, 844],
    [412, 915],
    [768, 1024],
    [1024, 768],
    [1366, 768],
    [1536, 864],
    [1920, 1080],
  ]
  const file = join(dirname(env.PRINTFLOW_DATABASE_PATH), 'Design project.pdf')
  execFileSync(python, ['backend/tests/print_samples.py', file, '6', 'make'], { cwd })
  const names = [
    'Design project.pdf',
    'Lab record.pdf',
    'Operating systems notes.pdf',
    'Seminar slides.pdf',
    'Research abstract.pdf',
  ]
  const submit = async (i) => {
    if (i) await click(a, 'Submit another document')
    const pdf = join(dirname(file), names[i])
    if (i) execFileSync(python, ['backend/tests/print_samples.py', pdf, String(i), 'make'], { cwd })
    await a.locator('input[type=file]').setInputFiles(pdf)
    if (i % 2) await click(a, 'Colour')
    await click(a, 'Get quote')
    await click(a, 'Confirm order')
    await a.getByText('Submission receipt · Order #' + (i + 1)).waitFor()
    await op.getByText(names[i], { exact: false }).first().waitFor()
  }
  await resize(a, 390, 844)
  await submit(0)
  await a.locator('article').first().getByText('PENDING').waitFor()
  await snap(a, 'confirmation')
  const pending = await a.context().newPage()
  await pending.setViewportSize({width:390,height:844})
  await pending.goto(new URL(await a.getByText('View order').getAttribute('href'),a.url()).href)
  await pending.getByText('PENDING',{exact:true}).waitFor()
  await snap(pending, 'customer-pending')
  await pending.close()
  assert.ok(events.get(op).includes('order.created'))
  assert.equal(await b.locator('article').count(), 0)
  await click(op, 'Approve order')
  await a.getByText(/Projected position 1/).waitFor()
  await a.getByText('View order').click()
  await live(a)
  await a.getByText(/Projected position 1/).waitFor()
  await snap(a, 'tracking')
  await click(op, 'Print PDF')
  const working = a.getByText('PROCESSING',{exact:true}).waitFor({timeout:3000})
    .then(()=>snap(a,'customer-processing'),()=>console.log('Processing shorter than observed frame'))
  await click(op, 'Generate PDF')
  await working
  await a.getByText('READY', { exact: true }).waitFor()
  await snap(a, 'ready')
  await a.getByLabel('Appearance').selectOption('dark')
  await snap(a, 'customer-dark')
  await a.getByLabel('Appearance').selectOption('system')
  assert.ok(events.get(a).includes('order.ready'))
  assert.ok(events.get(a).includes('order.processing'))
  const download = op.waitForEvent('download')
  await op.getByText('Download PDF').click()
  assert.equal(await (await download).failure(), null)
  await a.goto(new URL('/customer', a.url()).href)
  await live(a)
  for (let i = 1; i < 5; i++) {
    if (i === 1) {
      await a.locator('input[type=file]').setInputFiles(file)
      await click(a, 'Get quote')
      await click(a, 'Confirm order')
      await op.getByText(names[0]).nth(1).waitFor()
    } else await submit(i)
    if (i !== 4) await click(op.locator('article').first(), 'Approve order')
  }
  await a.getByText(/Projected position 3/).waitFor()
  await snap(op, 'orders')
  await op.getByRole('button', { name: /Order details #5/ }).click()
  await op.getByRole('dialog').waitFor()
  await snap(op, 'details')
  await op.keyboard.press('Escape')
  await visit('/queue')
  await op.getByLabel('Scheduling policy').selectOption('SJF')
  await a
    .locator('article')
    .nth(2)
    .getByText(/Projected position 1/)
    .waitFor()
  await op.locator('.toast').waitFor({state:'hidden'})
  await snap(op,'waiting')
  await op.getByText(/Projected timeline/).click()
  assert.equal(await op.locator('.sequence li').count(),3)
  const widths = await op.locator('.timeline span').evaluateAll(segments =>
    segments.map(el => el.getBoundingClientRect().width / Number(el.style.flexGrow)))
  assert.ok(Math.max(...widths)/Math.min(...widths)<1.01)
  await snap(op, 'queue')
  await visit('')
  await op.getByText('View all', { exact: false }).waitFor()
  await op.locator('article').nth(4).waitFor()
  await op.getByText('Available', { exact: true }).waitFor()
  await snap(op, 'overview')
  await op.getByLabel('Appearance').selectOption('dark')
  await snap(op, 'dark')
  await op.getByLabel('Appearance').selectOption('light')
  for (const [w, h] of sizes) {
    await resize(op, w, h)
    await resize(a, w, h)
    console.log('overflow check',w,h)
    if (w === 768) {
      await snap(op, 'tablet')
      await snap(a, 'tablet-customer')
    }
  }
  await resize(op, 1366, 768)
  await resize(a, 412, 915)
  await visit('/status')
  await op.getByRole('status').filter({hasText:'Connected'}).waitFor()
  await snap(op,'system')
  await visit('/analytics')
  await op.getByRole('heading', { name: 'Orders submitted' }).waitFor()
  await snap(op, 'analytics')
  await visit('/settings')
  await op.getByText('Save preferences').waitFor()
  await snap(op, 'settings')
  await visit('/orders')
  await op.locator('article').nth(4).waitFor()
  assert.equal(await b.locator('article').count(), 0)
  assert.ok(events.get(b).every((e) => ['queue.updated', 'heartbeat'].includes(e)))
  assert.ok(!(await b.getByText(names[0]).count()))
  console.log(
    'Real-time events',
    ...new Set(events.get(a)),
    'isolated B',
    ...new Set(events.get(b)),
  )
  await a.context().setOffline(true)
  await a.getByText('Offline', { exact: true }).waitFor()
  await click(op, 'Approve order')
  await a.context().setOffline(false)
  await live(a)
  await a.locator('article').first().getByText('QUEUED', { exact: true }).waitFor()
  assert.equal(await a.locator('article').count(), 5)
  await b.bringToFront()
  await a.bringToFront()
  await a.reload()
  await live(a)
  await a.locator('article').nth(4).waitFor()
  console.log(
    'WebSocket-only updates, separate customers, download, nine sizes, offline recovery, tab switch, reload passed',
  )
}
