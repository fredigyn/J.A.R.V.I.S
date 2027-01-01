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

rem Marca automatica: hash SHA256 do lock. Mudou o lock, reinstala sozinho (sem trocar nome na mao).
set "HASH="
for /f "skip=1 tokens=1" %%A in ('certutil -hashfile "%~dp0requirements-lock.txt" SHA256') do if not defined HASH set "HASH=%%A"
set "INSTALAR=1"
if defined HASH if exist "%VENV%\.deps-%HASH%" set "INSTALAR=0"
if "%INSTALAR%"=="1" (
  "%VPY%" -m pip install --disable-pip-version-check --upgrade "pip==26.3.1" >nul 2>&1
  "%VPY%" -m pip install --disable-pip-version-check -r requirements-lock.txt > "%TEMP%\jarvis-deps-install.log" 2>&1
  if errorlevel 1 exit /b 1
  if defined HASH echo ok>"%VENV%\.deps-%HASH%"
)

"%VPY%" main.py
exit /b %errorlevel%
