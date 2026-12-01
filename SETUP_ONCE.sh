#!/usr/bin/env bash
# =============================================================
#  SETUP_ONCE.sh  - Run once on your Linux/macOS machine
#  Downloads Python deps, Ollama, and AI models to pendrive
# =============================================================
set -e
cd "$(dirname "$0")"
ROOT="$(pwd)"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'

banner() { echo -e "\n${CYAN}  ================================================================${NC}"; \
           echo -e "${CYAN}   $1${NC}"; \
           echo -e "${CYAN}  ================================================================${NC}\n"; }

banner "CHANDU AI LAB - PENDRIVE SETUP (Run Once)"

# ---------- Check internet ----------
echo -e "  ${YELLOW}[1/6]${NC} Checking internet ..."
if ! ping -c1 8.8.8.8 &>/dev/null; then
    echo -e "  ${RED}[ERROR]${NC} No internet. Setup needs internet once to download everything."
    exit 1
fi
echo -e "        ${GREEN}OK${NC} - Internet available."

# ---------- Create folders ----------
echo -e "\n  ${YELLOW}[2/6]${NC} Creating folder structure ..."
mkdir -p "$ROOT/runtime/python" "$ROOT/runtime/ollama" \
         "$ROOT/models/ollama"  "$ROOT/data/uploads" "$ROOT/index_store"
echo -e "        ${GREEN}Done${NC}"

# ---------- Python venv ----------
echo -e "\n  ${YELLOW}[3/6]${NC} Setting up portable Python environment ..."
VENV="$ROOT/runtime/python"

if [ ! -f "$VENV/bin/python3" ] && [ ! -f "$VENV/bin/python" ]; then
    PY3=$(command -v python3 || command -v python)
    if [ -z "$PY3" ]; then
        echo -e "  ${RED}[ERROR]${NC} Python 3 not found. Install Python 3.10+ first."
        exit 1
    fi
    echo "        Creating venv with $PY3 ..."
    "$PY3" -m venv "$VENV"
else
    echo "        Venv already exists."
fi

PY="$VENV/bin/python3"
[ ! -f "$PY" ] && PY="$VENV/bin/python"

# ---------- Install Python packages ----------
echo -e "\n  ${YELLOW}[4/6]${NC} Installing Python packages into pendrive venv ..."
echo "        (fastapi, uvicorn, sentence-transformers, numpy, psutil ...)"
echo "        This may take 5-10 minutes on first run."
echo

"$PY" -m pip install --upgrade pip --quiet
"$PY" -m pip install \
    "fastapi>=0.115.0" \
    "uvicorn[standard]>=0.34.0" \
    "python-multipart>=0.0.18" \
    "jinja2>=3.1.4" \
    "pymupdf>=1.24.0" \
    "sentence-transformers>=3.0.0" \
    "numpy>=1.24.0" \
    "psutil>=5.9.0" \
    "requests>=2.31.0"

echo -e "\n        ${GREEN}All packages installed.${NC}"

# ---------- Ollama ----------
echo -e "\n  ${YELLOW}[5/6]${NC} Setting up Ollama (portable, no install needed) ..."
OLLAMA_BIN="$ROOT/runtime/ollama/ollama"

if [ -f "$OLLAMA_BIN" ]; then
    echo "        Ollama already exists."
else
    OS="$(uname -s)"
    ARCH="$(uname -m)"

    if [ "$OS" = "Darwin" ]; then
        echo "        Downloading Ollama for macOS ..."
        curl -L "https://github.com/ollama/ollama/releases/latest/download/ollama-darwin" \
             -o "$OLLAMA_BIN"
    elif [ "$OS" = "Linux" ]; then
        if [ "$ARCH" = "aarch64" ] || [ "$ARCH" = "arm64" ]; then
            echo "        Downloading Ollama for Linux ARM64 ..."
            curl -L "https://github.com/ollama/ollama/releases/latest/download/ollama-linux-arm64" \
                 -o "$OLLAMA_BIN"
        else
            echo "        Downloading Ollama for Linux x86_64 ..."
            curl -L "https://github.com/ollama/ollama/releases/latest/download/ollama-linux-amd64" \
                 -o "$OLLAMA_BIN"
        fi
    fi
    chmod +x "$OLLAMA_BIN"
    echo -e "        ${GREEN}Ollama downloaded.${NC}"
fi

# ---------- Pull AI models ----------
echo -e "\n  ${YELLOW}[6/6]${NC} Downloading AI models to pendrive ..."
export OLLAMA_MODELS="$ROOT/models/ollama"
export OLLAMA_HOST="127.0.0.1:11434"

echo "        Starting Ollama temporarily for model download ..."
"$OLLAMA_BIN" serve &>/dev/null &
OLLAMA_PID=$!
sleep 4

echo -e "\n        ${YELLOW}[Model 1/2]${NC} Pulling gemma3:4b (~2.5 GB) - Works on any machine ..."
"$OLLAMA_BIN" pull gemma3:4b
echo -e "        ${GREEN}gemma3:4b downloaded.${NC}"

echo -e "\n  ----------------------------------------------------------------"
echo "   Optional: Download a second model for better quality."
echo "     [1] mistral:latest  ~4 GB  - Good balance, fast"
echo "     [2] llama3:latest   ~4 GB  - General purpose"
echo "     [3] qwen3:14b       ~9 GB  - Best quality (needs 16+ GB RAM)"
echo "     [4] Skip"
echo "  ----------------------------------------------------------------"
read -rp "  Your choice (1/2/3/4): " CHOICE

case $CHOICE in
    1) "$OLLAMA_BIN" pull mistral:latest ;;
    2) "$OLLAMA_BIN" pull llama3:latest ;;
    3) "$OLLAMA_BIN" pull qwen3:14b ;;
    *) echo "        Skipping second model." ;;
esac

kill $OLLAMA_PID 2>/dev/null || true

banner "SETUP COMPLETE!"
echo "  Your pendrive is now fully self-contained."
echo "  On any Linux/macOS machine, just run:  ./START.sh"
echo
echo "  Pendrive structure:"
echo "    runtime/python/   - Portable Python venv"
echo "    runtime/ollama/   - Portable Ollama binary"
echo "    models/ollama/    - All AI model files"
echo
