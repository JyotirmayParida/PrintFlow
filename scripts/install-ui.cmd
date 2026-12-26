@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
call scripts\select-node.cmd || exit /b 1
node "%NPM_CLI%" --prefix frontend ci --no-fund --no-audit
