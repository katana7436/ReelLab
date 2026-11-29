@echo off
REM ReelLab for phone: keep this window open, then open the ReelLab app on your phone (same Wi-Fi).
REM The first time, Windows asks whether Python may use the network: allow "Private networks".
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo ReelLab is not installed yet - double-click INSTALL.bat first. & pause & exit /b 1)
"%~dp0.venv\Scripts\python.exe" companion.py %*
pause
