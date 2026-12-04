@echo off
setlocal
cd /d "%~dp0"
echo ================================================
echo   Archival Retrieval System - one-time setup
echo ================================================

where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% --version >nul 2>nul || (
  echo Python was not found. Install Python 3.10-3.12 from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during installation, then run setup.bat again.
  pause & exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  %PY% -m venv .venv || (echo Could not create the virtual environment. & pause & exit /b 1)
)

echo Installing packages (first time can take several minutes; AI libraries are ~1 GB)...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt || (
  echo.
  echo Some packages failed to install. Check the messages above.
  pause & exit /b 1
)

echo Installing name detection (optional)...
".venv\Scripts\python.exe" -m pip install -r requirements-extras.txt || echo   (optional component failed - the app will use simpler name detection)

echo.
set /p DEMO=Create a small demo archive in data\demo to try things out? [y/N] 
if /i "%DEMO%"=="y" ".venv\Scripts\python.exe" tools\make_demo_data.py

echo.
echo Setup complete. Start the app with run.bat
pause
