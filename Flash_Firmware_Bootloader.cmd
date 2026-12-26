@echo off
setlocal
cd /d "%~dp0"
"%~dp0app\python\python.exe" -I -B "%~dp0app\flasher.py" flash-bl "%~dp0firmware\fw_v0.6-hires.bin"
echo.
echo EXITCODE=%errorlevel%
endlocal & exit /b %errorlevel%
