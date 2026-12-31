@echo off
setlocal EnableExtensions
cd /d "%~dp0"

rem Entrada normal: relanca este mesmo BAT em modo oculto via VBScript.
if /i not "%~1"=="--hidden" (
  if exist "%~dp0iniciar_jarvis.vbs" (
    wscript.exe //B //NoLogo "%~dp0iniciar_jarvis.vbs"
    exit /b 0
  )
  echo [ERRO] iniciar_jarvis.vbs nao encontrado.
  pause
  exit /b 1
)

title J.A.R.V.I.S.
set "VENV=.venv"
set "VPY=%VENV%\Scripts\python.exe"

if not exist "%VPY%" (
  py -3.11 -m venv "%VENV%" >nul 2>&1
  if errorlevel 1 (
    python -m venv "%VENV%" >nul 2>&1
  )
  if not exist "%VPY%" exit /b 1
)

if not exist "%VENV%\.deps_v2" (
  "%VPY%" -m pip install --disable-pip-version-check --upgrade pip >nul 2>&1
  "%VPY%" -m pip install --disable-pip-version-check -r requirements.txt > "%TEMP%\jarvis-deps-install.log" 2>&1
  if errorlevel 1 exit /b 1
  echo ok>"%VENV%\.deps_v2"
)

"%VPY%" main.py
exit /b %errorlevel%
