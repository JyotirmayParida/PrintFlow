import assert from 'node:assert/strict'

export async function stabilization({op,a,b,click,origin}) {
  const visit = async slug => {
    await op.goto(origin+'/operator'+slug)
    await op.locator('header .Live').waitFor()
  }
  for(const slug of ['', '/orders']){
    const reads = {me:0, orders:0, queue:0, report:0}
    const count = req => {
      if(!new URL(req.url()).pathname.startsWith('/api/v1/operator/'))return
      const name = new URL(req.url()).pathname.split('/').pop()
      if(Object.hasOwn(reads,name)) reads[name]++
    }
    op.on('request', count)
    await visit(slug)
    await op.getByText(/No (matching )?orders/).waitFor()
    await op.waitForTimeout(500)
    op.off('request',count)
    console.log('initial reads',slug,reads)
    assert.deepEqual(reads,{me:1,orders:1,queue:1,report:slug?0:1})
  }
  await visit('/settings')
  const theme=op.getByLabel('Appearance')
  await theme.nth(1).selectOption('dark')
  assert.equal(await theme.first().inputValue(),'dark')
  await op.reload()
  await theme.nth(1).waitFor({state:'attached'})
  assert.equal(await theme.nth(1).inputValue(),'dark')
  await theme.first().selectOption('light')
  assert.equal(await theme.nth(1).inputValue(),'light')
  for(const page of [a,op]){
    const control=page.getByLabel('Appearance').first()
    await control.focus()
    await control.press('Home')
    assert.equal(await control.inputValue(),'system')
    for(const colorScheme of ['dark','light']){
      await page.emulateMedia({colorScheme})
      const contrast=await page.evaluate(()=>{
        const root=globalThis.document.documentElement
        const vars=globalThis.getComputedStyle(root)
        function lum(key){
          const raw=vars.getPropertyValue(key).trim().slice(1)
          const hex=raw.length===3?[...raw].map(c=>c+c).join(''):raw
          return [0.2126,0.7152,0.0722].reduce((sum,w,i)=>{
            const c=parseInt(hex.slice(2*i,2*i+2),16)/255
            return sum+w*(c<=0.04045?c/12.92:((c+0.055)/1.055)**2.4)
          },0)
        }
        return (lum('--ink')+.05)/(lum('--paper')+.05)
      })
      console.log('Ink contrast', colorScheme, Math.max(contrast,1/contrast))
      assert.ok(colorScheme==='dark'?contrast>4.5:contrast<1/4.5)
    }
  }
  console.log('appearance verified')
  const mono=op.locator('[name=mono_paise]')
  const save=op.getByText('Save preferences',{exact:true})
  const refresh=op.getByText('Refresh',{exact:true})
  await mono.fill('2.42')
  await op.getByText('Unsaved changes').waitFor()
  const accept=op.listeners('dialog')[0]
  op.off('dialog',accept)
  op.once('dialog',d=>d.dismiss())
  await refresh.click()
  assert.equal(await mono.inputValue(),'2.42')
  op.on('dialog',accept)
  await refresh.click()
  await op.getByText('Saved preferences').waitFor()
  assert.equal(await mono.inputValue(),'2.00')
  await mono.fill('3.20')
  await op.route('**/operator/preferences',r=>r.fulfill({status:403,json:{detail:'Test rejected'}}),{times:1})
  await save.click()
  await op.getByText('Test rejected').waitFor()
  assert.equal(await mono.inputValue(),'3.20')
  let writes=0
  op.on('request',r=>{if(r.method()==='PUT'&&r.url().endsWith('/preferences'))writes++})
  await save.evaluate(el=>{el.click();el.click()})
  await op.getByText('Saved preferences').waitFor()
  assert.equal(writes,1)
  assert.equal(await mono.inputValue(),'3.20')
  await mono.fill('3.40')
  const another=await op.context().newPage()
  await another.goto(op.url())
  await another.locator('[name=mono_paise]').fill('2.00')
  await another.locator('[name=aging_ms]').fill('14')
  await click(another,'Save preferences')
  await another.getByText('Saved preferences').waitFor()
  await op.getByText(/changed elsewhere/).waitFor()
  assert.equal(await mono.inputValue(),'3.40')
  assert.ok(await save.isDisabled())
  await refresh.click()
  await op.getByText('Saved preferences').waitFor()
  assert.equal(await mono.inputValue(),'2.00')
  await another.close()
  console.log('Settings conflict, refresh, failure and appearance passed')
  await visit('/orders')
  for(let i=0;i<2;i++){
    if(i){
      await a.waitForTimeout(6400)
      await click(a,'Submit another document')
    }
    await a.locator('input[type=file]').setInputFiles('../reference/sample.pdf')
    await click(a,'Get quote')
    if(!i)await a.route('**/customer/drafts',r=>r.fulfill({status:403,json:{detail:'Test blocked'}}),{times:1})
    await a.getByText('Confirm order',{exact:true}).evaluate(el=>{el.click();el.click()})
    await a.getByText('Submission receipt · Order #'+(i+1)).waitFor()
    if(!i)await a.getByText(/Drafts could not/).waitFor()
    await op.locator('article').first().getByText('PENDING',{exact:true}).waitFor()
    await click(op.locator('article').first(),'Approve order')
    await a.locator('article').first().getByText('QUEUED',{exact:true}).waitFor()
    assert.equal(await a.locator('article').count(),i+1)
  }
  await visit('/queue')
  await op.getByLabel('Priority for order 2').selectOption('HIGH')
  await op.getByText('Priority updated').first().waitFor()
  const policy=op.getByLabel('Scheduling policy')
  await policy.selectOption('AGING')
  await a.locator('article').first().getByText(/Projected position 1/).waitFor()
  await visit('')
  const next=op.locator('.overview section').filter({hasText:'Up next'}).locator('.row span').first()
  await next.filter({hasText:'#2'}).waitFor()
  await next.filter({hasText:'#1'}).waitFor()
  await a.locator('article').first().getByText(/Projected position 2/).waitFor()
  assert.equal(await b.locator('article').count(),0)
  console.log('Idle aging updated overview and customer')
  await visit('/queue')
  for(const choice of ['AGING','PRIORITY','SJF','FCFS']){
    if(choice!=='AGING'){
      const saved=op.waitForResponse(r=>r.url().endsWith('/scheduler/settings'))
      await policy.selectOption(choice)
      assert.equal((await (await saved).json()).policy,choice)
    }
    const timer=op.locator('[data-order="1"] [data-wait]')
    const first=parseInt(await timer.innerText())
    await op.waitForFunction(t=>parseInt(globalThis.document.querySelector('[data-order="1"] [data-wait]')?.textContent)>t,first,{timeout:3500})
  }
  await op.context().setOffline(true)
  await op.getByText('Offline',{exact:true}).waitFor()
  await op.context().setOffline(false)
  await op.locator('header .Live').waitFor()
  await op.reload()
  await op.locator('[data-wait]').first().waitFor()
  const first=parseInt(await op.locator('[data-wait]').first().innerText())
  await op.evaluate(()=>globalThis.document.dispatchEvent(new globalThis.Event('visibilitychange')))
  await op.waitForTimeout(1400)
  assert.ok(parseInt(await op.locator('[data-wait]').first().innerText())>first)
  console.log('All four elapsed clocks and restoration passed')
}
