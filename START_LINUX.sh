#!/usr/bin/env bash
# =============================================================
#  Chandu AI Lab - Portable AI Assistant  (Linux / macOS)
#  Run from USB pendrive on any Linux or macOS machine
# =============================================================
set -e
cd "$(dirname "$0")"

echo ""
echo "  ============================================================"
echo "    CHANDU AI LAB - Portable Offline AI Assistant"
echo "    USB Pendrive Edition  |  100% Private  |  No Internet"
echo "  ============================================================"
echo ""

# ---- Python: prefer bundled, then system ----
PY="./runtime/python/python3"
[ ! -x "$PY" ] && PY="$(command -v python3 || command -v python)"

if [ -z "$PY" ]; then
    echo "  [ERROR] Python 3 not found. Install it or add to runtime/python/"
    exit 1
fi

export PYTHONDONTWRITEBYTECODE=1
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false
export OLLAMA_ORIGINS="*"

echo "  Python  : $PY"

# ---- Ollama: start if installed but not running ----
if command -v ollama &>/dev/null; then
    if ! curl -s --max-time 1 http://localhost:11434/api/tags &>/dev/null; then
        echo "  Starting Ollama service ..."
        ollama serve &>/dev/null &
        sleep 3
    else
        echo "  Ollama already running on port 11434."
    fi
elif [ -x "./runtime/ollama/ollama" ]; then
    if ! curl -s --max-time 1 http://localhost:11434/api/tags &>/dev/null; then
        echo "  Starting pendrive Ollama ..."
        ./runtime/ollama/ollama serve &>/dev/null &
        sleep 4
    fi
else
    echo "  [WARN] Ollama not found. Inference will not work until Ollama is running."
fi

echo "  Launching assistant ..."
echo ""

"$PY" app/launcher.py "$@"
