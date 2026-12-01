@echo off
setlocal enabledelayedexpansion
title Chandu AI Lab - Mobile Model & APK Downloader
color 0E
cd /d "%~dp0"

echo.
echo  ================================================================
echo    CHANDU AI LAB - MOBILE AI SETUP (Download Models for OTG)
echo  ================================================================
echo.
echo  This will download lightweight GGUF models directly to:
echo     models\mobile_gguf\
echo  And the offline Android app installer to:
echo     android\PocketPal-AI.apk
echo.
echo  Once downloaded, you can plug this pendrive into any Android
echo  phone with an OTG cable and run the AI completely offline!
echo.
echo  ================================================================
echo.

set "PY=%~dp0runtime\python\python.exe"

REM Use portable Python if setup was done, else fallback to system python
if not exist "%PY%" (
    set "PY=python"
)

"%PY%" download_models.py

echo.
echo  Press any key to exit ...
pause >nul
