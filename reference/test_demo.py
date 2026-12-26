"""Run separately with Playwright and Chromium installed. Start app.py first."""
from playwright.sync_api import sync_playwright
import pymupdf as pdf
import os

with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv('CHROME'),args=['--no-proxy-server'])
    desk=browser.new_page()
    desk.goto('http://127.0.0.1:8765/desk')
    desk.wait_for_selector('#link[href]')
    url=desk.locator('#link').get_attribute('href')
    assert desk.locator('img').evaluate('i=>i.naturalWidth')>0
    for copies in [2,1]:
        phone=browser.new_page(viewport={'width':390,'height':844})
        phone.goto(url)
        assert phone.request.get(url.split('?')[0]+'orders').status==403
        phone.set_input_files('#file','sample.pdf')
        phone.fill('#copies',str(copies))
        phone.click('button.primary')
        phone.wait_for_selector('#ticket')
        assert '₹'+str(6*copies) in phone.inner_text('#details')
        desk.click('text=Approve',timeout=6000)
        desk.wait_for_function(f"document.querySelector('#summary').textContent.includes('{3-copies} queued')")
    print(desk.inner_text('#stats'))
    assert '9.0 s' in desk.inner_text('#stats') and '4.5 s' in desk.inner_text('#stats')
    desk.select_option('#policy','sjf')
    desk.wait_for_function("t=>document.querySelector('#run').textContent.includes(t)",arg=phone.inner_text('#ticket'))
    for n in [3,6]:
        desk.click('#run')
        with desk.expect_download(timeout=6000) as download:
            desk.click('text=Save PDF')
        with pdf.open(download.value.path(),filetype='pdf') as result:
            assert len(result)==n
            assert len(set(result[0].get_pixmap().pixel(100,200)))==1
        desk.once('dialog',lambda d:d.accept())
        desk.locator('article').filter(has_text='Ready').locator('button').click()
        desk.wait_for_selector('text=Save PDF',state='detached')
    print('Passed both output checks')
    browser.close()
