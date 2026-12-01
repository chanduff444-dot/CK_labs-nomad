"""
app.py - Quick Start for Portable Offline AI Assistant (Chandu AI Lab)
Runs FastAPI backend on 127.0.0.1:8501 and opens the browser.
"""

import os
import sys
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "app"))

import uvicorn
import hw_detect
import socket

if __name__ == "__main__":
    hw = hw_detect.detect()
    local_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        try:
            local_ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            pass

    print("=" * 60)
    print("   CHANDU AI LAB - PORTABLE OFFLINE AI ASSISTANT")
    print(f"   OS: {hw['os']} ({hw['arch']}) | RAM: {hw['ram_available_gb']} GB Free")
    print(f"   Inference Device: {hw['gpu']['name'] if hw['gpu'] else 'CPU'}")
    print("   100% Offline • Running on 127.0.0.1:8501")
    if local_ip != "127.0.0.1":
        print(f"   Emergency Mesh/Hotspot URL: http://{local_ip}:8501")
    print("=" * 60)
    
    # Auto-open browser
    try:
        webbrowser.open("http://127.0.0.1:8501")
    except Exception:
        pass
        
    uvicorn.run("app.main:app", host="0.0.0.0", port=8501, reload=False, log_level="info")
