@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
echo Checking Pro trials and paid Ultra monthly offer. No checkout will open.
%PY% -u "ultra_stack.py" %*
echo.
pause
