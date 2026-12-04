@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Please run setup.bat first.
  pause & exit /b 1
)
echo Updating packages for the Archival Retrieval System...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
echo.
echo Installing name detection (people, organisations, places)...
".venv\Scripts\python.exe" -m pip install -r requirements-extras.txt || echo   (optional component failed - the app will use simpler name detection)
echo.
where ollama >nul 2>nul && (
  echo Ollama found. Models on this computer:
  ollama list
  echo If the list is empty, run:  ollama pull llama3.2
) || (
  echo For "Ask the archive", install Ollama from https://ollama.com and then run:  ollama pull llama3.2
)
echo.
echo Done. Start the app with run.bat
pause
