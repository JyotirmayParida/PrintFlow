@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Missing project Python. See docs\SETUP.md.
  exit /b 1
)
set "PY=.venv\Scripts\python.exe"
if not exist ".venv\Scripts\ruff.exe" (
  echo Run uv sync --locked to install development dependencies.
  exit /b 1
)
"%PY%" -m pytest -q || exit /b 1
.venv\Scripts\ruff.exe check backend scripts || exit /b 1
.venv\Scripts\ruff.exe format --check backend scripts
