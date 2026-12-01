#!/data/data/com.termux/files/usr/bin/bash
# ==============================================================================
# Chandu AI Lab - Mobile Launcher for Android (Termux)
# Runs local llama-server + FastAPI backend 100% offline and opens the UI.
# ==============================================================================
set -e

DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$DIR"

termux-wake-lock 2>/dev/null || true

HOST="127.0.0.1"
if [ "$1" = "--lan" ]; then
    HOST="0.0.0.0"
fi

echo "============================================================"
echo "   CHANDU AI LAB - MOBILE EDITION (Android 100% Offline)"
echo "   Private • Local GGUF • Offline Map & Survival Hub"
echo "============================================================"
echo ""

# Pick best installed mobile GGUF (prefer Qwen2.5-1.5B for multilingual quality + speed)
MODEL=""
for m in "$DIR/models/mobile_gguf/qwen2.5-1.5b-instruct-q4_k_m.gguf" \
         "$DIR/models/mobile_gguf/Llama-3.2-1B-Instruct-Q4_K_M.gguf" \
         "$DIR/models/mobile_gguf/Llama-3.2-3B-Instruct-Q4_K_M.gguf" \
         "$DIR"/models/mobile_gguf/*.gguf \
         "$DIR"/models/*.gguf; do
    if [ -f "$m" ]; then
        MODEL="$m"
        break
    fi
done

if [ -z "$MODEL" ] || [ ! -f "$MODEL" ]; then
    echo "[ERROR] No GGUF model found in models/mobile_gguf/."
    echo "        Run DOWNLOAD_MOBILE_MODELS.bat on PC once to download mobile GGUF models."
    exit 1
fi

MODEL_NAME="$(basename "$MODEL" .gguf)"
CORES="$(nproc 2>/dev/null || echo 4)"
THREADS=$(( CORES > 4 ? 4 : CORES ))

echo "[*] Model   : $MODEL_NAME"
echo "[*] Threads : $THREADS (of $CORES CPU cores)"

# Kill any previous llama-server or uvicorn
pkill -f "llama-server" 2>/dev/null || true
pkill -f "uvicorn" 2>/dev/null || true
sleep 1

# Start llama-server on port 8080
echo "[*] Starting local llama-server on 127.0.0.1:8080 ..."
llama-server \
    -m "$MODEL" \
    --host 127.0.0.1 \
    --port 8080 \
    -c 2048 \
    -t "$THREADS" \
    --log-disable > /dev/null 2>&1 &
SERVER_PID=$!

trap "echo ''; echo 'Stopping Chandu AI Lab...'; kill $SERVER_PID 2>/dev/null || true; termux-wake-unlock 2>/dev/null || true; exit 0" INT TERM EXIT

# Wait up to 25s for llama-server to load GGUF
echo "[*] Loading model into RAM ..."
for i in $(seq 1 25); do
    if curl -s http://127.0.0.1:8080/health >/dev/null 2>&1; then
        echo "[✓] Model engine ready!"
        break
    fi
    sleep 1
done

# 100% Offline environment flags
export LLM_URL="http://127.0.0.1:8080"
export ACTIVE_MODEL="$MODEL_NAME"
export PORTABLE_ROOT="$DIR"
export HF_HUB_OFFLINE="1"
export TRANSFORMERS_OFFLINE="1"
export TOKENIZERS_PARALLELISM="false"
export PYTHONDONTWRITEBYTECODE="1"
export PYTHONPATH="$DIR:$DIR/app:$PYTHONPATH"

# Auto-open in Android browser
(sleep 2 && (termux-open-url http://127.0.0.1:8501 2>/dev/null || am start -a android.intent.action.VIEW -d http://127.0.0.1:8501 2>/dev/null || true)) &

echo ""
echo "============================================================"
echo "  ✓ CHANDU AI LAB IS LIVE → http://127.0.0.1:8501"
if [ "$HOST" = "0.0.0.0" ]; then
    echo "  ✓ LAN/Hotspot Mode Enabled on port 8501"
fi
echo "  Tip: Tap Chrome/Edge menu → 'Add to Home Screen' for app mode!"
echo "  Press Ctrl+C in Termux to stop."
echo "============================================================"
echo ""

python -m uvicorn main:app --app-dir "$DIR/app" --host "$HOST" --port 8501 --log-level warning
