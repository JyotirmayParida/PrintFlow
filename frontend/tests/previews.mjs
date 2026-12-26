import { chromium } from 'playwright-core'
import { readFileSync, existsSync } from 'node:fs'
const root = 'test-results/phase-08/'
const browser = await chromium.launch({ channel: 'chrome', headless: true })
try {
  for (const [name, width, columns, height, items] of [
    [
      'desktop',
      1400,
      2,
      390,
      'setup login overview orders details queue qr analytics settings dark',
    ],
    [
      'mobile',
      1280,
      4,
      650,
      'onboarding upload configure review confirmation tracking ready tablet-customer',
    ],
    [
      'baseline',
      1100,
      4,
      280,
      'status setup login operator pending queued customer upload configure review confirmed cancelled',
    ],
  ]) {
    if (name === 'baseline' && !existsSync(root + 'baseline/status.png')) continue
    const page = await browser.newPage({ viewport: { width, height: 400 } })
    const entries = items.split(' ').map((item) => {
      const image = readFileSync(
        root + (name === 'baseline' ? 'baseline/' : '') + item + '.png',
      ).toString('base64')
      return (
        '<section><h2>' + item + '</h2><img src="data:image/png;base64,' + image + '"></section>'
      )
    })
    await page.setContent(
      '<style>body{background:#e2e8f0;color:#0f172a;font:15px Segoe UI;margin:20px}main{display:grid;grid-template-columns:repeat(' +
        columns +
        ',1fr);gap:16px}h1{color:#115e59}h2{font-size:16px;text-transform:capitalize;margin:6px 0}img{display:block;width:100%;height:' +
        height +
        'px;object-fit:contain;object-position:top center}section{min-width:0}</style><h1>PrintFlow · ' +
        name +
        '</h1><main>' +
        entries.join('') +
        '</main>',
    )
    await page.screenshot({ path: root + 'phase08-' + name + '-preview.png', fullPage: true })
    await page.close()
  }
} finally {
  await browser.close()
}
