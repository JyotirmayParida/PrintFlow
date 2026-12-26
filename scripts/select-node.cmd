@echo off
rem Called inside the caller's setlocal scope.
set "NODE_DIR=%~dp0..\.tools\node-lts\node_modules\node-win-x64\bin"
set "NPM_DIR=%~dp0..\.tools\npm-pinned\node_modules\npm"
set "NPM_CLI=%NPM_DIR%\bin\npm-cli.js"
set "npm_config_cache=%~dp0..\.tools\npm-cache"
if not exist "%NODE_DIR%\node.exe" goto missing
if not exist "%NPM_CLI%" goto missing
set "PATH=%NODE_DIR%;%PATH%"
node -e "if(process.version!=='v24.24.0'||require(process.argv[1]).version!=='11.11.0')process.exit(1)" "%NPM_DIR%\package.json" || goto missing
exit /b 0
:missing
echo Expected local Node 24.24.0 and npm 11.11.0. See docs\SETUP.md.
exit /b 1
