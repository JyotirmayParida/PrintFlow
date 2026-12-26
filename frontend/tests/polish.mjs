import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'

export async function polish({op,a,click,snap,origin}){
  const visit = async route => {
    await op.goto(origin+'/operator/'+route)
    await op.locator('header .Live').waitFor()
  }
  async function fits(page){
    const errors = await page.evaluate(()=>{
      const doc=globalThis.document
      const width=doc.documentElement.clientWidth
      const errors=doc.documentElement.scrollWidth>width?['page']:[]
      for(const el of doc.querySelectorAll('button, input, select, a.btn')){
        const box=el.getBoundingClientRect()
        if(!box.width || el.closest('.scroll'))continue
        if(box.left < -1 || box.right>width+1)errors.push(el.getAttribute('name')||el.tagName)
      }
      return errors
    })
    assert.deepEqual(errors,[],page.url().split('#')[0]+' '+JSON.stringify(errors))
  }
  await visit('status')
  const connected=op.getByRole('status').filter({hasText:'Connected'})
  await connected.waitFor()
  let release
  const gate=new Promise(resolve=>{release=resolve})
  await op.route('**/api/v1/health',async route=>{
    await gate
    await route.fulfill({status:403,json:{detail:'Test rejected'}})
  },{times:1})
  await click(op,'Refresh connection')
  try {
    await op.getByRole('status').filter({hasText:/Checking/}).waitFor()
    assert.ok(await op.getByRole('button',{name:/Checking/}).isDisabled())
  } finally {release()}
  await op.getByRole('status').filter({hasText:'Unavailable'}).waitFor()
  await snap(op,'health-error')
  await click(op,'Retry connection')
  await connected.waitFor()
  await visit('analytics')
  await op.getByText('No activity in this period').first().waitFor()
  await snap(op,'empty-report')
  await visit('settings')
  const field = name=>op.locator('[name='+name+']')
  const save=op.getByText('Save preferences',{exact:true})
  await field('mono_paise').waitFor()
  assert.equal(await field('mono_paise').inputValue(),'2.00')
  assert.equal(await field('aging_ms').inputValue(),'60')
  assert.ok(await save.isDisabled())
  for(const [key,value] of [['mono_paise','1.999'],['mono_ms','1.0001'],['mono_paise','100000.01'],['setup_ms','-1']]){
    await field(key).fill(value)
    await op.locator('[name='+key+'][aria-invalid=true]').waitFor()
    await field(key).fill(key==='mono_paise'?'2.00':key==='mono_ms'?'3':'0')
  }
  const shop='Engineering campus · '+'North '.repeat(9)+'Desk'
  await field('shop_name').fill(shop)
  const values={mono_paise:'99999.99',colour_paise:'0.01',mono_ms:'0.001',colour_ms:'6.125',setup_ms:'0',aging_ms:'60.005'}
  for(const [k,v] of Object.entries(values))await field(k).fill(v)
  const saved=op.waitForResponse(r=>r.url().endsWith('/preferences')&&r.request().method()==='PUT')
  await save.click()
  const response=await (await saved).json()
  assert.deepEqual(Object.keys(values).map(k=>response[k]),[9999999,1,1,6125,0,60005])
  await op.getByText('Changes saved').waitFor()
  await op.reload()
  await field('mono_paise').waitFor()
  for(const [k,v] of Object.entries(values))assert.equal(await field(k).inputValue(),v)
  await a.reload()
  await a.getByText(shop).waitFor()
  await a.getByText('My orders',{exact:true}).click()
  await a.getByText('No orders yet.').waitFor()
  await a.getByText('New print',{exact:true}).click()
  const name='Semester-'+ 'project'.repeat(14)+'.pdf'
  await a.locator('input[type=file]').setInputFiles({name,mimeType:'application/pdf',buffer:readFileSync('../reference/sample.pdf')})
  await a.getByText(name).waitFor()
  await click(a,'Get quote')
  await a.getByText('₹299999.97',{exact:true}).waitFor()
  for(const [width,height] of [[320,568],[360,800],[390,844],[412,915],[768,1024],[1024,768],[1366,768],[1536,864],[1920,1080]]){
    for(const page of [op,a]){
      await page.setViewportSize({width,height})
      await page.emulateMedia({reducedMotion:'reduce'})
      await fits(page)
    }
    if(width<=768){
      const button=op.getByLabel('Toggle navigation')
      await button.focus()
      await op.keyboard.press('Enter')
      const menu=op.getByRole('dialog',{name:'Desk navigation'})
      await menu.waitFor()
      await op.keyboard.press('Tab')
      assert.ok(await menu.evaluate(el=>el.contains(globalThis.document.activeElement)))
      await op.keyboard.press('Escape')
      await menu.waitFor({state:'hidden'})
      assert.ok(await button.evaluate(el=>el===globalThis.document.activeElement))
    }
    console.log('Settings and quote fit',width,height)
  }
  await click(a,'Confirm order')
  await a.getByText('PENDING',{exact:true}).waitFor()
  await visit('orders')
  await op.setViewportSize({width:320,height:568})
  const details=op.getByRole('button',{name:/Order details/})
  await details.waitFor()
  await fits(op)
  await details.focus()
  await op.keyboard.press('Enter')
  await op.getByRole('dialog').getByText(name).waitFor()
  await fits(op)
  await op.keyboard.press('Escape')
  await op.getByRole('dialog').waitFor({state:'hidden'})
  assert.ok(await details.evaluate(el=>el===globalThis.document.activeElement))
  await op.keyboard.press('Enter')
  await click(op,'Close details')
  assert.ok(await details.evaluate(el=>el===globalThis.document.activeElement))
  await op.setViewportSize({width:1366,height:768})
  console.log('Units, navigation, customer tabs, long names and drawer passed')
}
