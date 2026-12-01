@echo off
setlocal enabledelayedexpansion
title Chandu AI Lab - SETUP (Run Once)
color 0B
cd /d "%~dp0"

echo.
echo  ================================================================
echo    CHANDU AI LAB - PENDRIVE SETUP  (Run this ONCE on your PC)
echo    This will download Python, Ollama and AI models to the drive.
echo  ================================================================
echo.

REM ==================== PATHS ====================
set "ROOT=%~dp0"
set "RUNTIME=%ROOT%runtime"
set "PY_DIR=%RUNTIME%\python"
set "OLLAMA_DIR=%RUNTIME%\ollama"
set "MODELS_DIR=%ROOT%models\ollama"
set "PY=%PY_DIR%\python.exe"
set "OLLAMA=%OLLAMA_DIR%\ollama.exe"

REM ==================== CHECK INTERNET ====================
echo  [STEP 1/6] Checking internet connection ...
ping -n 1 8.8.8.8 >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo  [ERROR] No internet connection. Setup needs internet once to download everything.
    pause & exit /b 1
)
echo         OK - Internet available.
echo.

REM ==================== CREATE FOLDERS ====================
echo  [STEP 2/6] Creating pendrive folder structure ...
for %%D in (runtime runtime\python runtime\ollama models\ollama data data\uploads index_store) do (
    if not exist "%ROOT%%%D" mkdir "%ROOT%%%D"
)
echo         Done.
echo.

REM ==================== DOWNLOAD PORTABLE PYTHON ====================
echo  [STEP 3/6] Setting up portable Python 3.11 ...

if exist "%PY%" (
    echo         Python already exists at runtime\python - skipping download.
) else (
    echo         Downloading Python 3.11.9 embeddable (Windows x64) ...
    set "PY_ZIP=%TEMP%\py_embed.zip"
    powershell -NoProfile -Command ^
      "Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip' -OutFile '%TEMP%\py_embed.zip' -UseBasicParsing"
    if not exist "%TEMP%\py_embed.zip" (
        echo  [ERROR] Failed to download Python. Check internet connection.
        pause & exit /b 1
    )
    echo         Extracting Python ...
    powershell -NoProfile -Command ^
      "Expand-Archive -Path '%TEMP%\py_embed.zip' -DestinationPath '%PY_DIR%' -Force"
    del "%TEMP%\py_embed.zip" 2>nul
    echo         Python extracted.
)

REM ---- Enable site-packages so pip works ----
if exist "%PY_DIR%\python311._pth" (
    powershell -NoProfile -Command ^
      "(Get-Content '%PY_DIR%\python311._pth') -replace '#import site','import site' | Set-Content '%PY_DIR%\python311._pth'"
)

REM ---- Download and install pip ----
if not exist "%PY_DIR%\Scripts\pip.exe" (
    echo         Installing pip into portable Python ...
    powershell -NoProfile -Command ^
      "Invoke-WebRequest -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile '%TEMP%\get-pip.py' -UseBasicParsing"
    "%PY%" "%TEMP%\get-pip.py" --no-warn-script-location
    del "%TEMP%\get-pip.py" 2>nul
    echo         pip installed.
) else (
    echo         pip already installed.
)

echo.

REM ==================== INSTALL PYTHON PACKAGES ====================
echo  [STEP 4/6] Installing Python packages into pendrive Python ...
echo         (fastapi, uvicorn, sentence-transformers, numpy, psutil ...)
echo         This may take 5-10 minutes on first run.
echo.

"%PY%" -m pip install --no-warn-script-location ^
    "fastapi>=0.115.0" ^
    "uvicorn[standard]>=0.34.0" ^
    "python-multipart>=0.0.18" ^
    "jinja2>=3.1.4" ^
    "pymupdf>=1.24.0" ^
    "sentence-transformers>=3.0.0" ^
    "numpy>=1.24.0" ^
    "psutil>=5.9.0" ^
    "requests>=2.31.0"

if %ERRORLEVEL% neq 0 (
    echo  [ERROR] Package installation failed. Check your connection and try again.
    pause & exit /b 1
)
echo.
echo         All Python packages installed.
echo.

REM ==================== DOWNLOAD OLLAMA ====================
echo  [STEP 5/6] Setting up Ollama (portable, no install needed) ...

if exist "%OLLAMA%" (
    echo         Ollama already exists at runtime\ollama - skipping.
) else (
    echo         Downloading Ollama for Windows ...
    set "OLL_ZIP=%TEMP%\ollama-win.zip"
    powershell -NoProfile -Command ^
      "Invoke-WebRequest -Uri 'https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip' -OutFile '%TEMP%\ollama-win.zip' -UseBasicParsing"
    if not exist "%TEMP%\ollama-win.zip" (
        echo  [WARN] Could not download Ollama zip. Trying direct exe download ...
        powershell -NoProfile -Command ^
          "Invoke-WebRequest -Uri 'https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.exe' -OutFile '%OLLAMA_DIR%\ollama.exe' -UseBasicParsing"
    ) else (
        echo         Extracting Ollama ...
        powershell -NoProfile -Command ^
          "Expand-Archive -Path '%TEMP%\ollama-win.zip' -DestinationPath '%OLLAMA_DIR%' -Force"
        del "%TEMP%\ollama-win.zip" 2>nul
        REM Find the exe inside extracted folder
        for /r "%OLLAMA_DIR%" %%F in (ollama.exe) do (
            if not "%%F"=="%OLLAMA%" copy "%%F" "%OLLAMA%" >nul 2>&1
        )
    )
    if exist "%OLLAMA%" (
        echo         Ollama downloaded successfully.
    ) else (
        echo  [ERROR] Ollama download failed. Please download manually from:
        echo          https://github.com/ollama/ollama/releases
        echo          and place ollama.exe inside runtime\ollama\
    )
)
echo.

REM ==================== PULL AI MODELS ====================
echo  [STEP 6/6] Downloading AI models to pendrive ...
echo         Models will be stored in: models\ollama\
echo         (This is the biggest step - 2 to 9 GB depending on model)
echo.

REM Point Ollama model storage to pendrive
set "OLLAMA_MODELS=%MODELS_DIR%"
set "OLLAMA_HOST=127.0.0.1:11434"

REM Start Ollama temporarily to pull models
echo         Starting temporary Ollama service for model download ...
start /min "" "%OLLAMA%" serve
timeout /t 5 /nobreak >nul

REM ---- Pull gemma3:4b as the default "always-available" model ----
echo.
echo         [Model 1/2] Pulling gemma3:4b (~2.5 GB) - Works on any PC ...
"%OLLAMA%" pull gemma3:4b
echo         gemma3:4b downloaded.

REM ---- Ask user which extra model to download ----
echo.
echo  ----------------------------------------------------------------
echo   Optional: Download a second model for better quality.
echo   Choose based on your pendrive free space:
echo.
echo     [1] mistral:latest  ~4 GB  - Good balance, fast
echo     [2] llama3:latest   ~4 GB  - General purpose
echo     [3] qwen3:14b       ~9 GB  - Best quality (needs 16+ GB RAM)
echo     [4] Skip            - Only use gemma3:4b
echo  ----------------------------------------------------------------
echo.
set /p CHOICE="  Your choice (1/2/3/4): "

if "%CHOICE%"=="1" (
    echo         Pulling mistral:latest ...
    "%OLLAMA%" pull mistral:latest
) else if "%CHOICE%"=="2" (
    echo         Pulling llama3:latest ...
    "%OLLAMA%" pull llama3:latest
) else if "%CHOICE%"=="3" (
    echo         Pulling qwen3:14b ...
    "%OLLAMA%" pull qwen3:14b
) else (
    echo         Skipping second model.
)

REM Stop temporary Ollama
taskkill /f /im ollama.exe >nul 2>&1
echo.

REM ==================== UPDATE models.json ====================
echo         Updating model catalogue ...
"%PY%" -c "
import json, os, pathlib
root = pathlib.Path(r'%ROOT%')
cfg_path = root / 'config' / 'models.json'
cfg = json.loads(cfg_path.read_text())
# Scan what was actually pulled
models_dir = root / 'models' / 'ollama' / 'models' / 'manifests' / 'registry.ollama.ai'
pulled = []
if models_dir.exists():
    for p in models_dir.rglob('*'):
        if p.is_file() and not p.name.startswith('.'):
            name = p.parent.name + ':' + p.name if p.parent.name != 'library' else p.name
            # build model name from path
            parts = list(p.parts[len(models_dir.parts):])
            if len(parts) >= 2:
                pulled.append(parts[-2] + ':' + parts[-1])
if pulled:
    cfg['installed_offline_models'] = list(set(pulled))
    cfg_path.write_text(json.dumps(cfg, indent=2))
    print('  Updated installed_offline_models:', pulled)
"
echo.

REM ==================== DONE ====================
echo  ================================================================
echo    SETUP COMPLETE!
echo.
echo    Your pendrive is now fully self-contained.
echo    On any Windows PC, just double-click:  START.bat
echo.
echo    Structure:
echo      runtime\python\     - Portable Python (no install needed)
echo      runtime\ollama\     - Portable Ollama (no install needed)
echo      models\ollama\      - All AI model files
echo  ================================================================
echo.
pause
