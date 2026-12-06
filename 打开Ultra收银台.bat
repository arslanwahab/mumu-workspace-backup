@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
echo This requests a checkout with a PAID Ultra item after an explicit confirmation.
echo Review the amount shown by Google Play before deciding anything.
%PY% -u "ultra_stack.py" --checkout %*
echo.
pause
