@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
echo Updating files from GitHub. This does not run the main program.
echo.
%PY% -u "update.py"
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" echo Update failed. Read the message above.
echo Press any key to close.
pause >nul
exit /b %RESULT%
