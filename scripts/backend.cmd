@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Missing project Python. See docs\SETUP.md.
  exit /b 1
)
set "PY=.venv\Scripts\python.exe"
"%PY%" scripts\port.py 8765 || exit /b 1
"%PY%" -c "import fastapi, uvicorn, pydantic_settings" || (
  echo Run uv sync --locked before starting the backend.
  exit /b 1
)
"%PY%" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765 --no-access-log --no-proxy-headers
