@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto python
py -3 -B Try_Core_Bot.py --connect-only %*
goto done
:python
python -B Try_Core_Bot.py --connect-only %*
:done
if errorlevel 1 echo Connection not confirmed. Check the running Basalt session and current key file.
pause
