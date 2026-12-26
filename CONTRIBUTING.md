# Contributing to PrintFlow

Read [README](README.md), [the owner’s handoff](docs/PRINTFLOW-HANDOFF.md), [AGENTS.md](AGENTS.md), [Progress](docs/PROGRESS.md), [Architecture](docs/ARCHITECTURE.md) and the relevant [stage prompt](prompts) in that order. Confirm the requested scope before writing code. Phase 09 is on hold.

## Fresh Windows 11 x64 checkout

Use a writable local NTFS directory. Install Git for Windows with Git Credential Manager, uv and a working Node/npm distribution for bootstrap. Chrome is needed for the browser tests. Windows PowerShell and the Windows libraries used by the PDF workers are required. Allow network access for initial downloads. Accept the private repository invitation and authenticate with GitHub in the browser if prompted.

```powershell
git clone https://github.com/JyotirmayParida/PrintFlow.git
Set-Location PrintFlow
git status -sb
$env:UV_CACHE_DIR = "$PWD\.uv-cache"
$env:UV_PYTHON_INSTALL_DIR = "$PWD\.uv-python"
$env:npm_config_cache = "$PWD\.tools\npm-cache"
uv python install 3.12.12 --no-bin
uv sync --locked --python 3.12.12
npm.cmd install --prefix .tools\node-lts --no-save --no-package-lock --ignore-scripts --no-audit --no-fund node-win-x64@24.24.0
npm.cmd install --prefix .tools\npm-pinned --no-save --no-package-lock --ignore-scripts --no-audit --no-fund npm@11.11.0
.\scripts\install-ui.cmd
.\scripts\migrate.cmd
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
```

Expect revision 0006 and no schema drift. Stop on errors. The development scripts require the root .venv and the two specific .tools subdirectories above. The Node selector checks both pinned versions and uses a process-local PATH. Avoid activating unrelated Python environments. No global package installation is needed.

The defaults work without configuration. Optional templates are [.env.example](.env.example) and [frontend/.env.example](frontend/.env.example). Copy to .env in the corresponding directory only if needed. VITE_ variables are visible to the browser. Keep credentials out of both templates. For existing installations stop the application and back up the SQLite file, sidecars, neighboring preferences and document directory together before upgrading. Never reset a live desk to fix setup.

## Run and verify

From separate PowerShell terminals at the root, run `.\scripts\backend.cmd` and `.\scripts\frontend.cmd`. Open [operator setup](http://127.0.0.1:5173/operator), create a disposable operator and check Settings. Keep QR links private. Use separate browser profiles for separate customer tickets. Stop each terminal with Ctrl+C.

For a phone demo stop both servers, then run `.\scripts\start-lan.cmd` on a network you control. Open [the local desk](http://127.0.0.1:8765/operator), verify the selected network and generate or rotate the QR. Scan on the same subnet. HTTP is unencrypted. Use synthetic data only. See [network checks](docs/LAN_SETUP.md).

```powershell
uv lock --check
uv pip check
.\scripts\test-backend.cmd
.\.venv\Scripts\ruff.exe check backend scripts
.\.venv\Scripts\ruff.exe format --check backend scripts
.\scripts\check-frontend.cmd
.\.venv\Scripts\python.exe -m backend.app.scheduling.simulator docs\aging-example.json
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --orders"
```

Run browser scenarios serially with ports 15173 and 18766 free. The LAN test also needs 8765 free. See [UI test matrix](docs/PHASE-08.7-UI-REFINEMENT.md). The tests use disposable databases. Do not point tests at an operator installation. The historical prototype is read-only. Its three-page synthetic sample is a browser fixture. To create a separate colour sample without using customer documents, run this from the root once.

```powershell
@'
from pathlib import Path
import pymupdf
dest = Path("runtime/demo/colour-test.pdf")
dest.parent.mkdir(parents=True, exist_ok=True)
if dest.exists():
    raise SystemExit("Choose another filename")
with pymupdf.open() as doc:
    for number, colour in enumerate([(1,0,0), (0,0.6,0), (0,0,1)], 1):
        page = doc.new_page()
        page.insert_text((60,100), f"Sample page {number}", fontsize=30)
        page.draw_circle((200,250), 80, fill=colour)
    doc.save(dest)
'@ | .\.venv\Scripts\python.exe -
```

## Where to work

- API routes and guards live under backend/app/api and core. Follow services into models and db for transactional changes. Keep migrations under backend/migrations.
- Scheduling policy, dispatch and the standalone simulator live under backend/app/scheduling. Keep simulated and measured times separate.
- React views and components live under frontend/src. Tests are in backend/tests and frontend/tests. Development launchers live under scripts.
- Update docs/PROGRESS.md with commands, evidence, limitations and the next permitted step. Preserve original prompts. Document new behavior alongside the owning subsystem.

## Troubleshooting

| Symptom | First check |
| --- | --- |
| Wrong Python or npm | Check the root .venv and both local .tools paths. Re-run bootstrap only for missing tools. |
| Port occupied | Identify the listener and stop only your own development instance. |
| Ready endpoint returns 503 | Verify the configured database and run migrations after backup. |
| Billing paused | Sign in and verify all six values in Settings. Database readiness alone is insufficient. |
| Phone cannot join | Confirm the same subnet, restart after adapter changes and rotate the QR. Never disable the firewall. |
| Worker fails | Check native Windows packages, available storage and the private Python interpreter. Preserve failed state for controlled retry. |

## Changes and review

Start from current main with `git switch -c fix/short-description` or `docs/topic`. Keep commits focused, for example `docs: clarify trusted LAN setup`. Check `git diff --check`, stage explicit paths and inspect `git diff --cached`. Exclude credentials, runtime files and unreviewed screenshots. When authorized, push your branch and open a pull request against main. Describe the problem, evidence, commands, limitations and any migration or rollback steps. Request owner review before merging.

For a new Codex session use the [handoff restart instruction](docs/PRINTFLOW-HANDOFF.md#first-instruction-for-a-new-partners-codex-session). State one authorized task, preserve existing work, verify on synthetic data and stop before the next phase. Publication authority for this checkpoint does not carry forward.
