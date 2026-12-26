@echo off
setlocal
cd /d "%~dp0"
"%~dp0app\python\python.exe" -I -B "%~dp0app\flasher.py" flash-bl "%~dp0firmware\fw_original_v3.00.01.bin"
echo.
echo EXITCODE=%errorlevel%
endlocal & exit /b %errorlevel%
