@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto python
py -3 -B Try_Core_Bot.py %*
goto done
:python
python -B Try_Core_Bot.py %*
:done
if errorlevel 1 pause
