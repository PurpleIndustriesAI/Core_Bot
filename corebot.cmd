@echo off
setlocal
py -3 "%~dp0Native\CoreBot_CLI.py" %*
exit /b %ERRORLEVEL%
