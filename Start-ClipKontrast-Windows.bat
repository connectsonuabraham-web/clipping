@echo off
title Clip Farming
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start-windows.ps1"
echo.
echo   Clip Farming has stopped. Press any key to close this window.
pause >nul
