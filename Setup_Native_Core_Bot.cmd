@echo off
setlocal
cd /d "%~dp0"
py -3 -B Native\Setup.py
if errorlevel 1 pause
