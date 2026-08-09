@echo off
title AI-AutoJS

set "ROOT=%~dp0"
set "VENV_PY=%ROOT%.venv\Scripts\python.exe"

if not exist "%VENV_PY%" (
    echo [Error] .venv not found, run: python -m venv .venv
    pause & exit /b 1
)

if "%1"=="--dev" goto dev
if "%1"=="--debug" goto debug

:prod
%VENV_PY% %ROOT%main.py
goto done

:dev
where npx >nul 2>&1 || (
    echo [Error] Node.js/npx not found, install Node.js first
    pause & exit /b 1
)
echo [Dev] Starting Vite dev server...
start "Vite" /D "%ROOT%frontend" cmd /c "npx vite --host"
timeout /t 3 /nobreak >nul
%VENV_PY% %ROOT%main.py
goto done

:debug
%VENV_PY% %ROOT%main.py --debug

:done
pause
