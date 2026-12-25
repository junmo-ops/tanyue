@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || goto failed
title TanYue
if exist "web\index.html" goto start
echo Building frontend...
if not exist "frontend\node_modules\.bin\vite.cmd" call npm.cmd --prefix frontend ci
if not exist "frontend\node_modules\.bin\vite.cmd" goto failed
call npm.cmd --prefix frontend run build || goto failed

:start
set "PYTHONUTF8=1"
set "PY=python"
where py.exe >nul 2>&1 && set "PY=py -3"
%PY% -u forum_api.py --trusted-lan
if errorlevel 1 goto failed
exit /b 0

:failed
echo Startup failed. Check the error above and make sure port 8000 is available.
pause
exit /b 1
