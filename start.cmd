@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv || goto fail
)
.venv\Scripts\python.exe -c "import tkcalendar, pystray" 2>nul || (
    .venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
)
start "" ".venv\Scripts\pythonw.exe" main.py
exit /b
:fail
pause
exit /b 1
