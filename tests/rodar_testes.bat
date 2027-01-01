@echo off
cd /d "%~dp0\.."
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -B -m unittest discover -s tests -v
  goto fim
)
python -B -m unittest discover -s tests -v
:fim
set ERRO=%ERRORLEVEL%
echo.
if "%ERRO%"=="0" (echo TODOS OS TESTES PASSARAM) else (echo ALGO FALHOU - tire uma foto desta tela)
pause
exit /b %ERRO%
