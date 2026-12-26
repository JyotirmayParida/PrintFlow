"""Single-process, temporary print desk for a trusted local network."""
import socket, threading, webbrowser, secrets, time, os
from pathlib import Path
from ipaddress import IPv4Address
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import Response, FileResponse
from reportlab.graphics.barcode.qr import QrCodeWidget
import pymupdf as pdf
import uvicorn

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
root = Path(__file__).parent
jobs = {}
access = secrets.token_urlsafe(18)
lock = threading.RLock()
ttl = 1800

def local_ip():
    if os.getenv("PRINTFLOW_IP"):
        return str(IPv4Address(os.environ["PRINTFLOW_IP"]))
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 80))
            return s.getsockname()[0]
    except OSError:
        return socket.gethostbyname(socket.gethostname())

address = local_ip()
link = f"http://{address}:8765/?shop={access}"

def owner(request: Request):
    if request.client.host != "127.0.0.1" or request.url.hostname != "127.0.0.1":
        raise HTTPException(403, "Open the desk on the laptop.")
    if request.method == "POST" and request.headers.get("x-desk") != "1":
        raise HTTPException(403)

def clean():
    with lock:
        for key in list(jobs):
            if time.time() - jobs[key]["created"] >= ttl:
                del jobs[key]

def cleanup_loop():
    while True:
        time.sleep(15)
        clean()

@app.get("/")
def phone():
    return FileResponse(root/"phone.html")

@app.get("/desk", dependencies=[Depends(owner)])
def desk():
    return FileResponse(root/"desk.html")

@app.get("/style.css")
def style():
    return FileResponse(root/"style.css")

@app.get("/qr", dependencies=[Depends(owner)])
def qr():
    code = QrCodeWidget(link).qr
    code.make()
    side = len(code.modules)+8
    cells = "".join(f"M{x+4} {y+4}h1v1h-1z" for y,row in enumerate(code.modules)
                    for x,black in enumerate(row) if black)
    return Response(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side} {side}" shape-rendering="crispEdges"><rect width="100%" height="100%" fill="white"/><path d="{cells}"/></svg>',media_type="image/svg+xml",headers={"Cache-Control":"no-store"})

def info(job):
    return {k:v for k,v in job.items() if k not in ("data","created")}

@app.post("/submit")
async def submit(request: Request, shop: str, copies: int, mode: str):
    if shop != access:
        raise HTTPException(403, "Scan the current QR code.")
    if not 1 <= copies <= 5 or mode not in ("mono","colour"):
        raise HTTPException(400,"Check print settings.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data)>5*1024*1024:
            raise HTTPException(413,"Maximum size is 5 MB.")
    try:
        with pdf.open(stream=bytes(data),filetype="pdf") as doc:
            if not data.startswith(b"%PDF-") or doc.needs_pass or not 1<=len(doc)<=20:
                raise ValueError()
            pages = len(doc)
            for page in doc:
                if not 1 <= max(page.rect.width,page.rect.height) <= 3000:
                    raise ValueError()
    except Exception:
        raise HTTPException(400,"Choose an unlocked PDF with 1–20 standard pages.")
    clean()
    with lock:
        if len(jobs)>=15:
            raise HTTPException(429,"Desk full. Ask the operator to clear finished orders.")
        token = secrets.token_urlsafe(20)
        job = dict(ticket=secrets.token_hex(3).upper(),pages=pages,copies=copies,
                   mode=mode,total=pages*copies*(2 if mode=="mono" else 10),
                   status="Pending",created=time.time(),data=bytes(data))
        jobs[token] = job
        return dict(token=token,**info(job))

@app.get("/status/{token}")
def status(token: str):
    clean()
    with lock:
        if token not in jobs:
            raise HTTPException(404,"Order removed or expired.")
        return info(jobs[token])

@app.get("/orders", dependencies=[Depends(owner)])
def orders():
    clean()
    with lock:
        return dict(link=link,items=[dict(token=k,**info(v)) for k,v in jobs.items()])

def render(job):
    # Flatten each source page so grayscale is visible in the actual output.
    space = pdf.csGRAY if job["mode"]=="mono" else pdf.csRGB
    with pdf.open(stream=job["data"],filetype="pdf") as source, pdf.open() as out:
        for page in source:
            pix = page.get_pixmap(matrix=pdf.Matrix(min(1.5,1300/max(page.rect.width,page.rect.height)),
                                                   min(1.5,1300/max(page.rect.width,page.rect.height))),colorspace=space)
            target = out.new_page(width=page.rect.width,height=page.rect.height)
            target.insert_image(target.rect,stream=pix.tobytes("jpeg",jpg_quality=88))
        out.select(list(range(len(source)))*job["copies"])
        return out.tobytes(garbage=3,deflate=True)

@app.post("/action/{token}/{action}", dependencies=[Depends(owner)])
async def action(token: str, action: str):
    clean()
    with lock:
        if token not in jobs:
            raise HTTPException(404,"Expired order.")
        job = jobs[token]
        if action=="delete":
            del jobs[token]
            return True
        if action=="approve" and job["status"]=="Pending":
            job["status"]="Queued"
            job["approved"]=time.time()
            return True
        if action=="run" and job["status"]=="Queued":
            try:
                job["data"]=render(job)
            except Exception:
                raise HTTPException(422,"Rendering failed. Remove this job and try another PDF.")
            job["status"]="Ready"
            return True
        raise HTTPException(409,"Order already changed.")

@app.get("/output/{token}", dependencies=[Depends(owner)])
def output(token: str):
    clean()
    with lock:
        job=jobs.get(token)
        if not job or job["status"]!="Ready":
            raise HTTPException(404)
        return Response(job["data"],media_type="application/pdf",headers={"Cache-Control":"no-store","Content-Disposition":f'attachment; filename="PrintFlow-{job["ticket"]}.pdf"'})

if __name__=="__main__":
    threading.Thread(target=cleanup_loop,daemon=True).start()
    print("Operator desk   http://127.0.0.1:8765/desk")
    threading.Timer(1.5,lambda:webbrowser.open("http://127.0.0.1:8765/desk")).start()
    uvicorn.run(app,host="0.0.0.0",port=8765,proxy_headers=False,access_log=False)
