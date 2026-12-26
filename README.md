# PrintFlow

[Developer Handover and Complete Project History](docs/PRINTFLOW-HANDOFF.md) ? [Windows setup](CONTRIBUTING.md) ? [Progress](docs/PROGRESS.md)

PrintFlow is a QR-based document printing and queue management system for a campus print desk. A student submits a PDF from a phone and sees the price before confirming. A desk operator approves the job, chooses a scheduling policy and downloads the resulting PDF.

**Development checkpoint ? 08.8B.** The application through 08.7 and local acceptance preparation through 08.8A are available for review. The complete physical phone checklist remains open. Windows packaging is on hold. This individual B.Tech project uses a virtual printer, requires no paid APIs and runs locally after installation.

![Operator workload, daily totals and recent orders with ticket identifiers masked](docs/assets/overview.png)

## Problem and solution

A busy print desk needs a reliable way to associate a document with the right customer, settle page and copy choices before approval and explain why one order runs before another. PrintFlow uses anonymous tickets, server-calculated quotations and an operator-controlled queue. Each completed job produces a PDF that can be inspected without printer hardware. The displayed order value records a quote. The application does not collect payments.

## Key features and workflow

| Choose a PDF | Review the price | Track the order |
| --- | --- | --- |
| ![Synthetic upload](docs/assets/upload.png) | ![Six impressions at two rupees each](docs/assets/review.png) | ![Queue position and projected delay](docs/assets/tracking.png) |

These are separate synthetic sessions with ticket identifiers masked.

```mermaid
sequenceDiagram
    participant C as Customer
    participant A as PrintFlow
    participant O as Operator
    participant W as PDF worker
    O->>A: Generate a desk QR
    C->>A: Join, upload PDF and select pages
    A-->>C: Return expiring quote
    C->>A: Confirm order
    A-->>O: Pending approval
    O->>A: Approve and dispatch
    A->>W: Claim job and send render plan
    W-->>A: Return validated PDF
    A-->>C: Notify status change
    O->>A: Download ready output
```

The default limits are 5 MiB, 20 source pages and one to five copies. For a local demo submit a three-page sample with two copies. At ?2 per monochrome impression the expected quote is ?12. Approve it under Orders. Choose Print Next or enable automatic dispatch. Verify six pages in the sequence 1, 2, 3, 1, 2, 3. Operator download is available for 30 minutes by default.

## System architecture and technology

```mermaid
flowchart LR
    Phone[Customer browser] -->|Trusted LAN| API[FastAPI and Uvicorn]
    Desk[Operator browser] -->|Loopback| API
    API -->|SQLAlchemy| DB[(SQLite)]
    API --> Q[Queue dispatcher]
    Q --> W[Isolated PDF worker]
    API --> V[PDF validation worker]
    API --> F[Private document storage]
    W -->|Validated output| Q
    API -. WebSocket events .-> Desk
    API -. WebSocket events .-> Phone
```

- **Frontend** uses React, strict TypeScript, Vite, Tailwind CSS, Lucide and local Inter fonts. Development uses a Vite proxy. The trusted LAN launcher serves the compiled UI and API together.
- **Backend** uses Python 3.12, FastAPI, Pydantic Settings, SQLAlchemy and Alembic. One Windows backend coordinates one desk and a single virtual printer.
- **Virtual printing** uses PyMuPDF in bounded subprocesses with Windows Job Objects. The worker respects page selection and collates copies. Grayscale output is rasterized. See [rendering limits](docs/VIRTUAL_PRINTER.md).

### Scheduling algorithms

| Policy | Selection rule | Practical trade-off |
| --- | --- | --- |
| FCFS | Earliest approval | A long job can delay smaller jobs |
| SJF | Shortest simulated service time | Short work can overtake large jobs |
| Priority | Highest assigned priority | Low priorities can wait longer |
| Priority with aging | Raise effective priority at waiting intervals | Reduces starvation risk |

The dispatcher is non-preemptive. Approval time and job ID break ties. Simulated service time combines setup and a mode-specific rate per impression. Actual PDF rendering duration measures worker execution. Neither estimates physical hardware performance. The standalone [simulator](docs/SIMULATOR.md) uses synthetic workloads.

### Database and transactional consistency

SQLite stores metadata, UTC events, integer-paise pricing snapshots and revisioned business settings. The service commits status and history together. Atomic claims prevent duplicate processing. Interrupted work requires recovery and controlled retry. Verify the outcome before retrying uncertain work.

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> QUEUED
    PENDING --> CANCELLED
    PENDING --> EXPIRED
    QUEUED --> PROCESSING
    QUEUED --> CANCELLED
    QUEUED --> EXPIRED
    PROCESSING --> READY
    PROCESSING --> FAILED
    FAILED --> QUEUED
    FAILED --> CANCELLED
    FAILED --> EXPIRED
    READY --> EXPIRED
    CANCELLED --> [*]
    EXPIRED --> [*]
```

### Real-time communication, security and privacy

Authorized WebSocket events trigger scoped refreshes. A polling fallback covers connection interruptions. Customer tickets isolate order histories. Role-specific sessions, CSRF checks and loopback restrictions protect operator actions. Keep credentials and QR links private. Store PDFs outside the web root and use synthetic documents for HTTP demonstrations. There is no public production deployment.

## Install and run on Windows 11

Start with Git, uv and npm.cmd on a 64-bit Windows machine. Follow the [fresh clone commands](CONTRIBUTING.md#fresh-windows-11-x64-checkout) to install Python 3.12.12, project-local Node 24.24.0, npm 11.11.0 and locked dependencies. See [Setup](docs/SETUP.md) for configuration.

For a prepared checkout, stop any existing server. Back up an existing desk before an upgrade. Run `.\scripts\migrate.cmd` to reach 0006. Launch these commands in separate PowerShell terminals at the root.

```powershell
.\scripts\backend.cmd
```

```powershell
.\scripts\frontend.cmd
```

Open [Operator](http://127.0.0.1:5173/operator), configure the shop once and sign in. Verify Settings before accepting orders. If billing is paused, enter and save the six verified prices and timings. A healthy API and ready database can coexist with paused billing. Open the QR customer link locally in a separate browser profile.

Check [System Status](http://127.0.0.1:5173/operator/status), [health](http://127.0.0.1:8765/api/v1/health), [readiness](http://127.0.0.1:8765/api/v1/ready) and [API docs](http://127.0.0.1:8765/docs). To test recovery on a disposable installation, stop the backend, refresh System Status, restart the backend and retry. Stop servers with Ctrl+C.

### Trusted LAN demonstration

Stop both development servers. Run `.\scripts\start-lan.cmd` on a private network you control. Open [the laptop desk](http://127.0.0.1:8765/operator), verify the selected address and generate or rotate the QR. Scan on the same subnet. A phone's loopback address points to the phone. Restart and rotate after a network change. Follow [LAN setup](docs/LAN_SETUP.md) and the [phone checklist](docs/PRINTFLOW-HANDOFF.md#finish-physical-acceptance).

### Testing

```powershell
.\scripts\test-backend.cmd
.\scripts\check-frontend.cmd
.\.venv\Scripts\python.exe -m backend.app.scheduling.simulator
```

See [stabilization](docs/PHASE-08.6-STABILIZATION.md) and [UI verification](docs/PHASE-08.7-UI-REFINEMENT.md) for historical results and browser commands. Use Chrome and disposable fixtures for end-to-end checks.

## Project structure and documentation

| Location | Responsibility |
| --- | --- |
| [backend/app](backend/app) | [Architecture](docs/ARCHITECTURE.md), [authentication](docs/AUTHENTICATION.md), [QR onboarding](docs/QR_ONBOARDING.md) |
| [backend/migrations](backend/migrations) | [Database design and lifecycle](docs/DATABASE.md) |
| [Services](backend/app/services) | [PDF intake](docs/DOCUMENT_PROCESSING.md), [pricing](docs/PRICING.md), [orders](docs/ORDER_MANAGEMENT.md) |
| [Scheduler](backend/app/scheduling) | [Policy rules](docs/SCHEDULING.md) and simulation |
| [frontend/src](frontend/src) | [Interface](docs/UI_DESIGN.md), [live updates](docs/REALTIME.md), [analytics](docs/ANALYTICS.md) |
| [Backend tests](backend/tests) and [browser tests](frontend/tests) | Regression and workflow checks |
| [scripts](scripts) and [prompts](prompts) | Windows helpers and original stage instructions |
| [reference](reference) | Read-only historical prototype and synthetic sample, separate from the application |

## Known limitations and roadmap

Single desk and virtual PDF output only. The trusted LAN demonstration uses unencrypted HTTP. Complete the current phone acceptance before advancing. Planned phases cover Windows release engineering (09), verification (10), controlled scheduling experiments (11) and academic submission (12).

## Developer handover

Read the [project history](docs/PRINTFLOW-HANDOFF.md), [contributor guide](CONTRIBUTING.md) and [engineering agreement](AGENTS.md) before starting a new stage. Preserve the current implementation and record evidence for each change.

**Author** ? [Jyotirmay Parida](https://github.com/JyotirmayParida)