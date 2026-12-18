@echo off
cd /d "%~dp0"
if exist .venv\Scripts\python.exe (.venv\Scripts\python diagnose.py) else (python diagnose.py)
if exist diagnostics.txt start notepad diagnostics.txt
pause
