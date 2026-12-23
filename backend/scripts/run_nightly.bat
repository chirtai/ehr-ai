@echo off
rem Runs every nightly job. Schedule this file with Windows Task Scheduler.
rem Docker Desktop must be running, because the jobs need PostgreSQL and Qdrant.
cd /d "%~dp0.."
if not exist "..\backups" mkdir "..\backups"
echo ===== %date% %time% ===== >> "..\backups\nightly.log"

rem The README creates .venv in the project root; older setups have it in backend
set "PYTHON=..\.venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
    echo ERROR: no .venv found in the project root or in backend >> "..\backups\nightly.log"
    exit /b 1
)

"%PYTHON%" -m jobs.run all >> "..\backups\nightly.log" 2>&1
exit /b %errorlevel%
