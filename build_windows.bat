@echo off
setlocal
cd /d "%~dp0"

py -3.11 -m pip install --upgrade pip
if errorlevel 1 exit /b 1

py -3.11 -m pip install -r requirements.txt
if errorlevel 1 exit /b 1

py -3.11 -m PyInstaller --noconfirm --clean --onefile --windowed --paths . --name "PC Automation" --collect-all pynput --collect-all PySide6 app\main.py
if errorlevel 1 exit /b 1

echo.
echo Build complete: dist\PC Automation.exe
pause
