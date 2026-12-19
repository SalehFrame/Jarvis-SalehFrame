@echo off
if not exist "%~dp0Jarvis.exe" (
  echo Jarvis.exe was not found. Run install.bat first.
  pause
  exit /b 1
)
set "FILE=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\jarvis_start.bat"
> "%FILE%" echo @echo off
>> "%FILE%" echo if not exist "%~dp0Jarvis.exe" (del "%%~f0" ^& exit /b)
>> "%FILE%" echo start "" /d "%~dp0." "%~dp0Jarvis.exe"
echo Done: Jarvis will start with Windows. To undo it, run uninstall.bat and tick "Start Jarvis with Windows".
pause
