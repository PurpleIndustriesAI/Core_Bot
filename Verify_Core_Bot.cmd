@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto python
py -3 -B Tools\Verify_Package.py
goto done
:python
python -B Tools\Verify_Package.py
:done
if errorlevel 1 echo Verification failed. Review the actual error above.
pause
