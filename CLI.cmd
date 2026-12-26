@echo off
setlocal
cd /d "%~dp0"
"%~dp0app\python\python.exe" -I -B "%~dp0app\host_app\cli.py" %*
echo.
echo EXITCODE=%errorlevel%
endlocal & exit /b %errorlevel%
