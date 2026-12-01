@echo off
title Portable Offline AI Assistant - Chandu AI Lab
cd /d "%~dp0"
set "PY=%~dp0runtime\python-win\python.exe"
if not exist "%PY%" set "PY=python"
set PYTHONDONTWRITEBYTECODE=1
set HF_HUB_OFFLINE=1
set TRANSFORMERS_OFFLINE=1
"%PY%" app\launcher.py %*
echo.
pause
