@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
call scripts\select-node.cmd || exit /b 1
cd frontend || exit /b 1
if not exist "node_modules\vite\bin\vite.js" (
  echo Missing UI dependencies. Run scripts\install-ui.cmd from the project root.
  exit /b 1
)
node "%NPM_CLI%" run check || exit /b 1
node "%NPM_CLI%" run build
