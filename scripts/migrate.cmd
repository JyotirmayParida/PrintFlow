@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto missing
"%PY%" -c "import alembic, sqlalchemy" || goto missing
"%PY%" -m alembic upgrade head || exit /b 1
"%PY%" -m alembic current || exit /b 1
exit /b 0
:missing
echo Missing Python or database dependencies. See docs\SETUP.md and run uv sync --locked.
exit /b 1
