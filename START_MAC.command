#!/bin/bash
cd "$(dirname "$0")"
xattr -dr com.apple.quarantine runtime 2>/dev/null
export PYTHONPATH="$PWD/runtime/pylibs-macos:$PYTHONPATH"
export PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
python3 app/launcher.py "$@"
