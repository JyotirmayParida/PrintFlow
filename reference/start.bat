@echo off
cd /d "%~dp0"
if exist .venv\ready goto run
where uv >nul 2>&1
if errorlevel 1 goto fallback
uv venv --python 3.12 .venv || goto fail
uv pip install --python .venv\Scripts\python.exe -r requirements.txt || goto fail
goto ready
:fallback
python -m venv .venv || goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
:ready
echo OK>.venv\ready
:run
.venv\Scripts\python.exe app.py
:fail
pause
