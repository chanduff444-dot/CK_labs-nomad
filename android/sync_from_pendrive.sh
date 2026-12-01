#!/data/data/com.termux/files/usr/bin/bash
# ==============================================================================
# Chandu AI Lab - Fast Pendrive -> Android Termux Updater
# Updates app code, UI, offline POIs & Survival Vault in seconds without
# wiping your saved mobile chats/waypoints or re-copying 4GB GGUF models.
#
# Usage:
#   bash android/sync_from_pendrive.sh /path/to/pendrive/MINOR_PROJECT
#   bash android/sync_from_pendrive.sh /path/to/pendrive/MINOR_PROJECT --with-models
# ==============================================================================
set -e

SRC="$1"
WITH_MODELS="$2"
DEST="$HOME/MINOR_PROJECT"

# Auto-detect pendrive or Downloads folder if SRC not provided
if [ -z "$SRC" ]; then
    for cand in /storage/*/MINOR_PROJECT \
                "$HOME/storage/external-1/MINOR_PROJECT" \
                "$HOME/storage/shared/Download/MINOR_PROJECT" \
                "$HOME/storage/shared/MINOR_PROJECT"; do
        if [ -f "$cand/app/main.py" ]; then
            SRC="$cand"
            break
        fi
    done
fi

if [ -z "$SRC" ] || [ ! -f "$SRC/app/main.py" ]; then
    echo "[ERROR] Could not find MINOR_PROJECT folder automatically."
    echo "        Pass the pendrive folder path explicitly, e.g.:"
    echo "        bash android/sync_from_pendrive.sh /storage/XXXX-XXXX/MINOR_PROJECT"
    exit 1
fi

echo "============================================================"
echo "  CHANDU AI LAB - Syncing Updates to Android Termux"
echo "  Source : $SRC"
echo "  Target : $DEST"
echo "============================================================"

mkdir -p "$DEST/data" "$DEST/models/mobile_gguf"

# Stop running servers before updating
pkill -f "uvicorn" 2>/dev/null || true
pkill -f "llama-server" 2>/dev/null || true

# Copy updated code, UI, config, scripts & offline databases (preserves memory & map_store.db)
for item in app templates static config android; do
    if [ -d "$SRC/$item" ]; then
        echo "[*] Updating $item/ ..."
        rm -rf "$DEST/$item"
        cp -r "$SRC/$item" "$DEST/$item"
    fi
done

for d in data/map_poi data/survival_vault; do
    if [ -d "$SRC/$d" ]; then
        echo "[*] Updating $d/ ..."
        mkdir -p "$DEST/$d"
        cp -rf "$SRC/$d/." "$DEST/$d/"
    fi
done

# Optionally copy mobile GGUF models (or if none exist yet on phone)
if [ "$WITH_MODELS" = "--with-models" ] || [ -z "$(ls -A "$DEST/models/mobile_gguf" 2>/dev/null)" ]; then
    if [ -d "$SRC/models/mobile_gguf" ]; then
        echo "[*] Copying mobile GGUF models (this may take 1-2 min) ..."
        cp -u "$SRC/models/mobile_gguf/"*.gguf "$DEST/models/mobile_gguf/" 2>/dev/null || \
        cp "$SRC/models/mobile_gguf/"*.gguf "$DEST/models/mobile_gguf/"
    fi
fi

# Strip Windows CRLF line endings from shell scripts & make executable
sed -i 's/\r$//' "$DEST/android/"*.sh 2>/dev/null || true
chmod +x "$DEST/android/"*.sh

echo ""
echo "============================================================"
echo "  ✓ UPDATE COMPLETE! Your saved chats & map data were kept."
echo "  Launch now with:"
echo "    cd ~/MINOR_PROJECT && bash android/start_android.sh"
echo "============================================================"
