import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdirSync, writeFileSync, unlinkSync } from 'node:fs'
import { join, dirname } from 'node:path'

export async function printer({op,a,b,click,snap,python,env,cwd}) {
  const database = env.PRINTFLOW_DATABASE_PATH
  const output = process.argv.includes('--lan') ? dirname(database) : join(cwd, 'demonstration-artifacts')
  mkdirSync(output,{recursive:true})
  const capture = (p,name) => snap(p,'printer-'+name,[
    p.locator('[data-private]'), p.getByAltText('Customer onboarding code'),
    p.getByText(/Signed in as/),p.locator('h1').filter({hasText:/^PF-/}),
    p.getByText(/Order #|Processing order #|Expires /i).filter({visible:true}),
  ])
  const item = p => p.locator('article').first()
  const sample = (path,n,action) => execFileSync(python,['backend/tests/print_samples.py',path,String(n),action],{cwd,encoding:'utf8'})
  for (const n of [3,10,1]) {
    const source = join(dirname(database),'Sample-'+n+'.pdf')
    sample(source,n,'make')
    if(n!==3) await click(a,'Submit another document')
    await a.locator('input[type=file]').setInputFiles(source)
    await a.getByText('Print mode',{exact:true}).waitFor()
    if(n===10) {
      await click(a,'Colour')
      await click(a,'Custom')
      await a.getByLabel('Page range').fill('2,5,8')
      await click(a,'Increase copies')
    }
    await click(a,'Increase copies')
    await click(a,'Get quote')
    await a.getByText(n===10?'₹90.00':n===3?'₹12.00':'₹4.00',{exact:true}).first().waitFor()
    await click(a,'Confirm order')
    await item(a).getByText('PENDING',{exact:true}).waitFor()
    await click(op,'Refresh orders')
    await click(item(op),'Approve order')
    await item(op).getByText('QUEUED',{exact:true}).waitFor()
    if(n===3) await capture(op,'queued')
    await click(item(op),'Print PDF')
    await op.getByText((n===3?6:n===10?9:2)+' output pages').waitFor()
    if(n===3) await capture(op,'dialog')
    const filler = database+'.files/outputs/test-quota'
    if(n===1) writeFileSync(filler,Buffer.alloc(1048576))
    const accepted = op.waitForResponse(r=>r.url().endsWith('/print'))
    await click(op,'Generate PDF')
    assert.equal((await accepted).status(),202)
    if(n===3) {
      const progress = item(op).getByText('PROCESSING',{exact:true})
      if(await progress.isVisible() || await progress.waitFor({timeout:1200}).then(()=>true,()=>false)) await capture(op,'processing')
    }
    if(n===1) {
      await item(op).getByText('FAILED',{exact:true}).waitFor()
      await item(a).getByText('FAILED',{exact:true}).waitFor()
      assert.equal(await a.getByText(/Submitted for approval/).count(),0)
      unlinkSync(filler)
      await capture(op,'failure')
      await click(item(op),'Retry to queue')
      await item(op).getByText('QUEUED',{exact:true}).waitFor()
      await capture(op,'retry')
      console.log('Failure and operator retry verified')
      break
    }
    await item(op).getByText('READY',{exact:true}).waitFor()
    await item(a).getByText('READY',{exact:true}).waitFor()
    assert.equal(await a.getByText(/Submitted for approval/).count(),0)
    const link = item(op).getByRole('link',{name:'Download PDF'})
    await link.waitFor()
    if(n===3) await capture(op,'ready')
    await link.hover()
    await capture(op,'download-'+n)
    const download=op.waitForEvent('download')
    await link.click()
    const dest=join(output,n===3?'monochrome-six.pdf':'colour-nine.pdf')
    await (await download).saveAs(dest)
    console.log(sample(dest,n,'verify'))
    const result=await a.request.get(new URL(await link.getAttribute('href'),a.url()).href)
    assert.equal(result.status(),process.argv.includes('--lan') ? 403 : 401)
    await click(a,'Refresh orders')
    await item(a).getByText('READY',{exact:true}).waitFor()
    await capture(a,'customer-'+n)
    await click(b,'Refresh orders')
    await b.getByText('No orders yet.').waitFor()
  }
  console.log(execFileSync(python,['-c',`import sqlite3,sys
with sqlite3.connect(sys.argv[1]) as db:
 print(db.execute("select page_count,file_size_bytes,round((julianday(completed_at)-julianday(processing_started_at))*86400,3) from documents join print_jobs on print_jobs.id=job_id where document_type='output' order by job_id").fetchall())`,database],{encoding:'utf8'}))
}
