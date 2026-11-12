@echo off
rem Runs every nightly job. Register it with Windows Task Scheduler (see the Step 10 guide).
cd /d "%~dp0.."
if not exist "..\backups" mkdir "..\backups"
call .venv\Scripts\activate.bat
echo ===== %date% %time% ===== >> "..\backups\nightly.log"
python -m jobs.run all >> "..\backups\nightly.log" 2>&1
exit /b %errorlevel%
