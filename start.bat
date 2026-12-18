@echo off
cd /d "%~dp0"
if not exist Jarvis.exe (echo Run install.bat first. & pause & exit /b 1)
Jarvis.exe
