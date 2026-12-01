#!/usr/bin/env bash
# =============================================================
#  START.sh  - Double-click / run on ANY Linux or macOS machine
#  Everything runs from the pendrive. No install needed.
# =============================================================
cd "$(dirname "$0")"
ROOT="$(pwd)"

CYAN='\033[0;36m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'

echo
echo -e "${CYAN}  ============================================================${NC}"
echo -e "${CYAN}    CHANDU AI LAB  |  Portable Offline AI Assistant${NC}"
echo -e "${CYAN}    USB Edition  |  100%% Private  |  No Internet Required${NC}"
echo -e "${CYAN}  ============================================================${NC}"
echo

# ---------- Find pendrive Python ----------
PY=""
for candidate in \
    "$ROOT/runtime/python/bin/python3" \
    "$ROOT/runtime/python/bin/python" \
    "$ROOT/runtime/python/python3" \
    "$ROOT/runtime/python/python"; do
    if [ -f "$candidate" ]; then PY="$candidate"; break; fi
done

OLLAMA_BIN="$ROOT/runtime/ollama/ollama"

echo -e "  ${YELLOW}[1/4]${NC} Checking pendrive runtime ..."
if [ -z "$PY" ]; then
    echo -e "  ${RED}[ERROR]${NC} Portable Python not found in runtime/python/"
    echo "         Please run SETUP_ONCE.sh first."
    exit 1
fi
if [ ! -f "$OLLAMA_BIN" ]; then
    echo -e "  ${RED}[ERROR]${NC} Portable Ollama not found in runtime/ollama/"
    echo "         Please run SETUP_ONCE.sh first."
    exit 1
fi
echo -e "        ${GREEN}OK${NC} - Python: $PY"

# ---------- Environment ----------
export OLLAMA_MODELS="$ROOT/models/ollama"
export OLLAMA_HOST="127.0.0.1:11434"
export OLLAMA_ORIGINS="*"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false
export PYTHONDONTWRITEBYTECODE=1
export PORTABLE_ROOT="$ROOT"

# Make pendrive Python the one used
export PATH="$ROOT/runtime/python/bin:$ROOT/runtime/ollama:$PATH"

echo -e "\n  ${YELLOW}[2/4]${NC} Checking AI models on pendrive ..."
if [ ! -d "$ROOT/models/ollama/models" ]; then
    echo -e "  ${YELLOW}[WARN]${NC} No models found in models/ollama/"
    echo "         Run SETUP_ONCE.sh to download models."
else
    echo -e "        ${GREEN}Models folder found.${NC}"
fi

echo -e "\n  ${YELLOW}[3/4]${NC} Starting Ollama from pendrive ..."
if curl -s --max-time 1 http://127.0.0.1:11434/api/tags &>/dev/null; then
    echo -e "        ${GREEN}Ollama already running.${NC}"
else
    # On macOS exFAT drives (noexec), copy binary to /tmp first
    if ! [ -x "$OLLAMA_BIN" ]; then
        echo "        Drive may be noexec, copying Ollama to /tmp ..."
        TMP_OLLAMA="/tmp/chandurai_ollama"
        cp "$OLLAMA_BIN" "$TMP_OLLAMA"
        chmod +x "$TMP_OLLAMA"
        OLLAMA_BIN="$TMP_OLLAMA"
    fi
    "$OLLAMA_BIN" serve &>/dev/null &
    OLLAMA_PID=$!
    echo -n "        Waiting for Ollama"
    for i in $(seq 1 12); do
        sleep 1; echo -n "."
        if curl -s --max-time 1 http://127.0.0.1:11434/api/tags &>/dev/null; then
            echo -e " ${GREEN}Ready!${NC}"; break
        fi
    done
fi

echo -e "\n  ${YELLOW}[4/4]${NC} Launching Chandu AI Lab ..."
echo
echo -e "  ${CYAN}============================================================${NC}"
echo -e "  ${CYAN}  READY! Open your browser and visit:${NC}"
echo -e "  ${CYAN}                                      ${NC}"
echo -e "  ${CYAN}         http://127.0.0.1:8501        ${NC}"
echo -e "  ${CYAN}                                      ${NC}"
echo -e "  ${CYAN}  Press Ctrl+C to stop.               ${NC}"
echo -e "  ${CYAN}============================================================${NC}"
echo

# Auto-open browser
(sleep 3 && (
    if command -v xdg-open &>/dev/null; then xdg-open http://127.0.0.1:8501
    elif command -v open &>/dev/null; then open http://127.0.0.1:8501
    fi
)) &

"$PY" app/launcher.py --no-browser "$@"

# Cleanup on exit
kill $OLLAMA_PID 2>/dev/null || true
