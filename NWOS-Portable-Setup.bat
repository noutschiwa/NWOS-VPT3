@echo off
setlocal
set "SOURCE_ROOT=%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
    py -3 "%SOURCE_ROOT%NWOS-Portability\python\install_nwos.py" %*
    exit /b %errorlevel%
)
where python >nul 2>nul
if not errorlevel 1 (
    python "%SOURCE_ROOT%NWOS-Portability\python\install_nwos.py" %*
    exit /b %errorlevel%
)
echo Python 3.10 or newer is required for NWOS Portable.
echo Install Python from python.org, then run this installer again.
exit /b 1
