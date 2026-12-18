@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1
if errorlevel 1 (
  echo.
  echo Setup stopped. Run install.bat again to continue where it stopped.
  pause
)
