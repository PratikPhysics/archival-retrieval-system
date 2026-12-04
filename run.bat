@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First run: please run setup.bat once.
  pause & exit /b 1
)
echo Starting Archival Retrieval System... (keep this window open; it shows indexing progress)
".venv\Scripts\python.exe" app.py %*
if errorlevel 1 pause
