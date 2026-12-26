import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

// Exercise the real API in the two authenticated, disposable browser contexts.
export async function stress({op,a,origin,snap}) {
  const base = origin+'/api/v1/'
  async function write(page, role, path, data, pdf=false, method='POST') {
    const url=base+role+'/'
    const {csrf}=await (await page.request.get(url+'csrf')).json()
    const headers={Origin:origin,'X-CSRF-Token':csrf}
    if(pdf)Object.assign(headers,{'Content-Type':'application/pdf','X-PDF-Name':'Lab.pdf'})
    const result=await page.request.fetch(url+path,{method,data,headers})
    assert.ok(result.ok(),path+' '+result.status())
    return result.json()
  }
  const prefs=await (await op.request.get(base+'operator/preferences')).json()
  await write(op,'operator','preferences',{...prefs,mono_ms:1,colour_ms:86400000},false,'PUT')
  const pdf=readFileSync('../reference/sample.pdf')
  for(let i=0;i<12;i++){
    const {draft_id}=await write(a,'customer','drafts',pdf,true)
    const {quote_id}=await write(a,'customer','quotes',{
      draft_id,pages:'1',copies:1,print_mode:i===5?'colour':'mono',
    })
    const {order_id}=await write(a,'customer','orders',{draft_id,quote_id})
    await write(op,'operator','orders/'+order_id+'/approve',{})
  }
  await op.goto(origin+'/operator/queue')
  await op.getByText(/Projected timeline/).click()
  assert.equal(await op.locator('.sequence li').count(),12)
  const bars=await op.locator('.timeline span').evaluateAll(list=>list.map(el=>Number(el.style.flexGrow)))
  assert.equal(bars.filter(n=>n===1).length,11)
  assert.equal(bars[5],86400000)
  await op.locator('.sequence li').last().scrollIntoViewIfNeeded()
  await snap(op,'long-queue')
  for(const page of [op,a]){
    await page.setViewportSize({width:683,height:384})
    await page.evaluate(()=>globalThis.document.fonts.ready)
    assert.ok(await page.evaluate(()=>globalThis.document.documentElement.scrollWidth<=683))
    // Test 2x content zoom separately from the reduced layout viewport.
    await page.setViewportSize({width:1366,height:768})
    const style=await page.addStyleTag({content:'html {zoom: 2}'})
    await page.evaluate(()=>globalThis.document.fonts.ready)
    assert.ok(await page.evaluate(()=>globalThis.document.documentElement.scrollWidth<=1366))
    await style.evaluate(node=>node.remove())
  }
  console.log('Twelve jobs, extreme durations, 683px reflow and 2x CSS zoom passed')
}
