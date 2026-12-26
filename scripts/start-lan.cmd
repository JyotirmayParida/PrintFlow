@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
echo PrintFlow LAN Mode
if not exist ".venv\Scripts\python.exe" (
  echo Missing local Python. Run uv sync --locked first.
  goto failed
)
call scripts\select-node.cmd || goto failed
if not exist "frontend\node_modules\vite\bin\vite.js" (
  echo Run scripts\install-ui.cmd first.
  goto failed
)
.venv\Scripts\python.exe -c "import fastapi, uvicorn, sqlalchemy, pymupdf, win32job, qrcode, argon2, pydantic_settings" || goto failed
pushd frontend
node "%NPM_CLI%" run build
if errorlevel 1 (
  popd
  goto failed
)
popd
.venv\Scripts\python.exe -m backend.lan %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo LAN start failed. See docs\LAN_SETUP.md.
if not defined PRINTFLOW_AUTOMATED pause
exit /b 1
