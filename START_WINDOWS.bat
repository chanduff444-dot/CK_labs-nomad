@echo off
title Chandu AI Lab - Portable AI Assistant
color 0A
cd /d "%~dp0"

echo.
echo  ============================================================
echo    CHANDU AI LAB - Portable Offline AI Assistant
echo    USB Pendrive Edition  ^|  100%% Private ^| No Internet
echo  ============================================================
echo.

REM ---- Use bundled Python if present on pendrive, else system Python ----
set "PY=%~dp0runtime\python-win\python.exe"
if not exist "%PY%" (
    where python >nul 2>&1
    if %ERRORLEVEL%==0 ( set "PY=python" ) else (
        echo  [ERROR] Python not found.
        echo  Either install Python 3.10+ or add it to runtime\python-win\
        pause & exit /b 1
    )
)

REM ---- Offline flags: disable all HuggingFace telemetry ----
set PYTHONDONTWRITEBYTECODE=1
set HF_HUB_OFFLINE=1
set TRANSFORMERS_OFFLINE=1
set TOKENIZERS_PARALLELISM=false

REM ---- Allow Ollama CORS from file:// origins if running standalone ----
set OLLAMA_ORIGINS=*

echo  [1/3] Detected Python: %PY%
echo  [2/3] Checking Ollama on localhost:11434 ...

REM ---- Try to start Ollama if installed but not running ----
where ollama >nul 2>&1
if %ERRORLEVEL%==0 (
    curl -s --max-time 1 http://localhost:11434/api/tags >nul 2>&1
    if %ERRORLEVEL% neq 0 (
        echo         Ollama installed but not running, attempting to start ...
        start /min "" ollama serve
        timeout /t 3 /nobreak >nul
    ) else (
        echo         Ollama already running on port 11434.
    )
) else (
    echo         [WARN] Ollama not found in PATH. Make sure it is on this pendrive.
    echo         Expected: %~dp0runtime\ollama\ollama.exe
    REM Try pendrive-local Ollama
    if exist "%~dp0runtime\ollama\ollama.exe" (
        start /min "" "%~dp0runtime\ollama\ollama.exe" serve
        timeout /t 4 /nobreak >nul
        echo         Started pendrive Ollama.
    )
)

echo  [3/3] Launching FastAPI backend ...
echo.

"%PY%" app\launcher.py %*

echo.
pause
