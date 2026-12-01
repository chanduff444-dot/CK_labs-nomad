#!/data/data/com.termux/files/usr/bin/bash
# ==============================================================================
# Chandu AI Lab - One-time Setup for Android (inside Termux, arm64-v8a)
# ==============================================================================
set -e

echo "============================================================"
echo "   CHANDU AI LAB - ANDROID TERMUX SETUP"
echo "============================================================"
echo ""
echo "[1/4] Requesting storage access (Tap 'ALLOW' on pop-up) ..."
termux-setup-storage || true
sleep 2

echo "[2/4] Updating Termux packages ..."
pkg update -y

echo "[3/4] Installing Python, numpy, curl, llama-cpp & termux-api ..."
pkg install -y python python-numpy curl llama-cpp termux-api

echo "[4/4] Installing FastAPI, Uvicorn & core Python packages ..."
pip install --upgrade pip
pip install fastapi "uvicorn[standard]" pydantic python-multipart

echo ""
echo "============================================================"
echo "  SETUP COMPLETE! Run Chandu AI Lab 100% offline anytime:"
echo "    bash android/start_android.sh"
echo "  Or share over phone hotspot:"
echo "    bash android/start_android.sh --lan"
echo "============================================================"
