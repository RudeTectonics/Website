@echo off
setlocal
title RudeTectonics preview
cd /d "%~dp0"

if not exist "%~dp0tools\serve.ps1" goto :notextracted
if not exist "%~dp0site\index.html" goto :notextracted

"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\serve.ps1"
if errorlevel 1 goto :failed
goto :eof

:notextracted
echo.
echo   The preview files were not found next to this file.
echo   Please extract the whole ZIP first: right-click the ZIP file, choose "Extract All...",
echo   then open the extracted folder and double-click START_RUDETECTONICS.bat again.
echo.
pause
exit /b 1

:failed
echo.
echo   The preview server stopped with an error. See the messages above.
echo.
pause
exit /b 1
