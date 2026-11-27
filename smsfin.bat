@echo off
cd /d "%~dp0"
title smsfin
:menu
cls
echo  smsfin
echo  ------
echo   1  Dashboard (opens in browser; re-run to restart it)
echo   2  Health check (doctor)
echo   3  Preview the Telegram report (nothing is sent)
echo   4  Send due reports now
echo   5  Answer Telegram questions live
echo   6  Back up the database now
echo   7  Install the hourly scheduled run
echo   8  Sign in to Google again
echo   9  Quit
echo.
choice /c 123456789 /n /m "Choose 1-9: "
if errorlevel 9 exit /b
if errorlevel 8 (python -m smsfin auth & goto done)
if errorlevel 7 (powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install_task.ps1 & goto done)
if errorlevel 6 (python -m smsfin backup & goto done)
if errorlevel 5 (python -m smsfin listen & goto done)
if errorlevel 4 (python -m smsfin run & goto done)
if errorlevel 3 (python -m smsfin run --dry-run & goto done)
if errorlevel 2 (python -m smsfin doctor & goto done)
start "" http://localhost:8765
python -m smsfin serve
:done
echo.
pause
goto menu
