@echo off
setlocal enabledelayedexpansion
title Chandu AI Lab
color 0A
cd /d "%~dp0"

REM ==============================================================
REM  START.bat  - Double-click on ANY Windows PC (no install)
REM  Everything runs from the pendrive itself.
REM ==============================================================

set "ROOT=%~dp0"
set "PY=%ROOT%runtime\python\python.exe"
set "OLLAMA=%ROOT%runtime\ollama\ollama.exe"
set "MODELS_DIR=%ROOT%models\ollama"
set "OLLAMA_HOST=127.0.0.1:11434"
set "OLLAMA_PORT=11434"

cls
echo.
echo  ============================================================
echo    CHANDU AI LAB   ^|  Portable Offline AI Assistant
echo    USB Edition  ^|  100%% Private  ^|  No Internet Required
echo  ============================================================
echo.

REM -------- STEP 1: Check pendrive has been set up --------
if not exist "%PY%" (
    echo  [ERROR] Portable Python not found at runtime\python\python.exe
    echo.
    echo  This pendrive has NOT been set up yet.
    echo  Please run  SETUP_ONCE.bat  first (requires internet, done only once).
    echo.
    pause & exit /b 1
)

if not exist "%OLLAMA%" (
    echo  [ERROR] Portable Ollama not found at runtime\ollama\ollama.exe
    echo.
    echo  Please run  SETUP_ONCE.bat  first to download Ollama.
    echo.
    pause & exit /b 1
)

echo  [1/4] Pendrive runtime found. OK.
echo.

REM -------- STEP 2: Set environment - ALL paths on pendrive --------
REM Tell Ollama to store/read models from our pendrive folder
set "OLLAMA_MODELS=%MODELS_DIR%"

REM Offline mode - no HuggingFace / internet calls
set "HF_HUB_OFFLINE=1"
set "TRANSFORMERS_OFFLINE=1"
set "TOKENIZERS_PARALLELISM=false"
set "PYTHONDONTWRITEBYTECODE=1"

REM Allow browser to talk to Ollama even if page is opened as file://
set "OLLAMA_ORIGINS=*"

REM Add portable Python scripts to PATH (needed for uvicorn etc)
set "PATH=%ROOT%runtime\python;%ROOT%runtime\python\Scripts;%ROOT%runtime\ollama;%PATH%"

echo  [2/4] Checking for AI models on pendrive ...
set "MODELS_EXIST=0"
if exist "%MODELS_DIR%\models\manifests" (
    for /d %%D in ("%MODELS_DIR%\models\manifests\*") do set "MODELS_EXIST=1"
)

if "!MODELS_EXIST!"=="0" (
    echo.
    echo  [WARN] No AI models found in models\ollama\
    echo         Run SETUP_ONCE.bat to download models to this pendrive.
    echo         Without models Ollama cannot generate responses.
    echo.
    echo  Continuing anyway (you can still browse the UI) ...
    echo.
    timeout /t 3 /nobreak >nul
) else (
    echo         Models found on pendrive. OK.
)
echo.

REM -------- STEP 3: Start Ollama from pendrive --------
echo  [3/4] Starting Ollama from pendrive ...

REM Check if Ollama is already running on this port
curl -s --max-time 1 http://127.0.0.1:%OLLAMA_PORT%/api/tags >nul 2>&1
if %ERRORLEVEL%==0 (
    echo         Ollama already running on port %OLLAMA_PORT%. OK.
) else (
    echo         Launching Ollama (pendrive binary) ...
    start /min "Ollama Engine" "%OLLAMA%" serve

    REM Wait for Ollama to be ready (up to 15 seconds)
    set "TRIES=0"
    :WAIT_OLLAMA
    timeout /t 2 /nobreak >nul
    curl -s --max-time 1 http://127.0.0.1:%OLLAMA_PORT%/api/tags >nul 2>&1
    if %ERRORLEVEL%==0 goto OLLAMA_READY
    set /a TRIES+=1
    if !TRIES! lss 8 goto WAIT_OLLAMA
    echo  [WARN] Ollama did not respond in time. Continuing anyway...
    goto OLLAMA_DONE
    :OLLAMA_READY
    echo         Ollama engine is ready on port %OLLAMA_PORT%. OK.
    :OLLAMA_DONE
)
echo.

REM -------- STEP 4: Launch FastAPI backend --------
echo  [4/4] Starting Chandu AI Lab backend ...
echo.
echo  ============================================================
echo   READY!  Open your browser and go to:
echo.
echo            http://127.0.0.1:8501
echo.
echo   (It will also open automatically in a few seconds)
echo  ============================================================
echo.

REM Open browser after 3 second delay (async)
start "" cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:8501"

REM Crash Recovery Loop
set "CRASH_COUNT=0"
:RUN_BACKEND
"%PY%" app\launcher.py --no-browser
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    set /a CRASH_COUNT+=1
    echo.
    echo  [ALERT] Assistant stopped with code %EXIT_CODE% at %TIME%.
    echo  [RECOVERY] Attempting automatic recovery (Attempt !CRASH_COUNT! of 3) ...
    echo [CRASH] Exit code: %EXIT_CODE% at %DATE% %TIME% >> data\crash.log
    if !CRASH_COUNT! leq 3 (
        timeout /t 2 /nobreak >nul
        goto RUN_BACKEND
    ) else (
        echo  [ERROR] Multiple consecutive crashes detected. Check data\crash.log for details.
    )
)

echo.
echo  ============================================================
echo   Chandu AI Lab has stopped. Close this window or press any key.
echo  ============================================================
echo.

REM Cleanup: stop Ollama we started
taskkill /f /im ollama.exe >nul 2>&1

pause
