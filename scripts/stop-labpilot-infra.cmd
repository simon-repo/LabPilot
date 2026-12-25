@echo off
setlocal
cd /d "%~dp0.."
"%~dp0..\apps\backend\.venv\Scripts\python.exe" "%~dp0labpilot_local.py" --stop-infra
if errorlevel 1 pause
