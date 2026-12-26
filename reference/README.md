# PrintFlow • campus demo

A single-operator FastAPI application with a mobile upload form, polling every 1.5 seconds, an in-memory queue and a virtual PDF printer. The desk runs in a browser. No cloud account, database, payment service or printer is required.

## Windows 11
1. Extract the ZIP. Connect your laptop and phone to the same trusted private network. A phone hotspot with the laptop connected is worth trying if campus Wi-Fi isolates clients.
2. Double-click start.bat. Internet is needed to install the Python packages once. The script prefers uv with Python 3.12, otherwise it uses Python on PATH. If Windows cannot find Python or uv, open Anaconda Prompt inside the extracted folder and run start.bat. Allow the server on private networks only. Keep the terminal open.
3. Open http://127.0.0.1:8765/desk on the laptop if it doesn't open automatically. Scan the QR or click Open customer page on the laptop. A new link is generated on each launch.
4. Upload sample.pdf twice, first with two copies and then with one. Approve the larger job first. Switch queue policies and check which ticket the Print button names. Run one job at a time and save each PDF. The phone shows the current ticket until you leave the page.
5. Stop the server with Ctrl+C. Start again using the same launcher. To override a wrong network address, run ipconfig in Command Prompt, identify the laptop's Wi-Fi IPv4 address and run set PRINTFLOW_IP=192.168.1.23 with your own address, then start.bat in that same window.

## Experiment
The desk selects the next approved job when you click Print. FCFS uses approval time. SJF sorts by pages times copies with FCFS ties. Both are non-preemptive. The simulator assumes simultaneous availability, one printer and 3 seconds per page. For 6 pages followed by 3, FCFS waits are 0 and 18 seconds. SJF waits are 0 and 9 seconds. The means are 9 and 4.5 seconds. These are illustrative model results. Real rendering speed and physical printer throughput are separate measurements. Consider testing staggered arrivals and aging as an extension.

## Limits and testing
Use trusted sample files only. This local HTTP demo lacks encryption, malicious-document isolation, production authentication and abuse protection. Do not expose it publicly. The operator must connect from loopback. Each order is held in RAM for about 30 minutes from submission, until removed or until shutdown. Saved downloads remain on disk. Up to 15 orders, 5 MB and 20 pages each, 1–5 copies. Rendering flattens text into images and may reduce quality. No physical printer or OS spooler is involved. Rates are illustrative, in rupees. The server validates order state while the desktop chooses the next ticket.

Run .venv\Scripts\python.exe test_api.py for local HTTP tests. Optional browser automation requires a running desk with an empty queue, Playwright and Chromium installed separately. Run test_demo.py in that environment. The browser test has not been verified. No browser automation dependency is needed for normal use.
