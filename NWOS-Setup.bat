@echo off
rem Standardinstallation: migrierter NWOS-Python-Kern, kein .NET erforderlich.
call "%~dp0NWOS-Portable-Setup.bat" --launch %*
set "NWOS_SETUP_EXIT_CODE=%ERRORLEVEL%"
echo.
pause
exit /b %NWOS_SETUP_EXIT_CODE%
