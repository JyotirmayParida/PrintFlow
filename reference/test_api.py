"""Run python test_api.py from the project directory with no server running."""
import http.client, json, threading
from app import app, access, pdf, uvicorn
from pathlib import Path
import time

server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=18765,log_level="error"))
threading.Thread(target=server.run,daemon=True).start()
time.sleep(.6)
def call(url,body=None,expected=200):
    conn=http.client.HTTPConnection("127.0.0.1",18765,timeout=8)
    conn.request("GET" if body is None else "POST",url,body,{"x-desk":"1"})
    res=conn.getresponse()
    data=res.read()
    assert res.status==expected,(res.status,data[:100])
    conn.close()
    return data
assert b'<svg' in call('/qr')
assert b'Print queue' in call('/desk')
for mode,copies in [('mono',2),('colour',1)]:
    url=f'/submit?shop={access}&copies={copies}&mode={mode}'
    call(url,b'bad',400)
    job=json.loads(call(url,Path('sample.pdf').read_bytes()))
    assert job['total']==(12 if mode=='mono' else 30)
    token=job['token']
    base='/action/'+token+'/'
    call(base+'run',b'',409)
    call(base+'approve',b'')
    call(base+'run',b'')
    call(base+'run',b'',409)
    with pdf.open(stream=call('/output/'+token),filetype='pdf') as doc:
        assert len(doc)==3*copies
        pixel=doc[0].get_pixmap().pixel(100,200)
        assert (len(set(pixel))==1)==(mode=='mono')
    call(base+'delete',b'')
    call('/status/'+token,expected=404)
    print(mode,'passed')
server.should_exit=True
