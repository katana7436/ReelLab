@echo off
REM Downloads the reference reels in reference\<project>\links.txt and analyses their style.
REM No links yet? It asks you for one.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo ReelLab is not installed yet - double-click INSTALL.bat first. & pause & exit /b 1)
"%~dp0.venv\Scripts\python.exe" fetch_refs.py %*
pause
