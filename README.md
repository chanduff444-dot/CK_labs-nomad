# CK Labs Nomad
### Portable 100% Offline AI & Off-Grid Field Intelligence Suite
**By [Chandu AI Lab Works (CK Labs)](https://github.com/CHANDRAJIT-KAMALAKKANNAN-CK-LABS)** · USB Pendrive & Android Edition · Zero Internet · Zero Cloud

---

## Overview

**CK Labs Nomad** is a self-contained, privacy-first, 100% offline AI workspace designed to run directly from a **USB pendrive on any PC** or locally on **Android (Termux / USB OTG)** without cloud APIs, telemetry, or internet connectivity.

Beyond general local chat, Nomad unifies **grounded Document Q&A (Hybrid RAG)**, a **6-phase Offline Tactical Map & GPS Intelligence engine**, **7-language offline translation with neural female speech**, an **Off-Grid Disaster Survival Hub**, **local encrypted memory**, and a **3D real-time Neural Pipeline Graph**.

---

## Key Features

### 1. Local Multi-Model AI & Unified Offline Context Router
* **Hardware-Aware Auto-Selection (`app/model_select.py`):** Automatically inspects CPU cores/threads, AVX2, RAM, memory pressure, disk space, and GPU VRAM to pick the optimal quantized model (`Q4_K_M` / `Q5_K_M` via Ollama or `llama-server`) and dynamically calculate safe KV-cache context length.
* **Unified Offline Context Router (`app/context_router.py`):** Automatically grounds chat responses using all local stores — uploaded RAG documents, Survival Vault protocols, Offline Emergency Facilities, SQLite Map Intelligence (waypoints, active hazards, field notes), Saved Research, and Long-Term Memory — with strict anti-hallucination guardrails for live/real-time queries.
* **Rich Markdown & Export:** Zero-CDN Markdown and code-block rendering, 1-click **Copy**, **Save Code/File**, **Export DOCX**, and optional local Stable Diffusion image generation.

### 2. Hybrid Document Q&A (RAG)
* **Multi-Format Ingestion (`app/rag.py`):** Supports **PDF** (with OCR fallback via `pytesseract`), **DOCX**, **TXT**, **Markdown**, and **CSV**.
* **Hybrid Retrieval & Reranking:** Combines dense semantic embeddings (`all-MiniLM-L6-v2` / `multilingual-e5-small` cosine similarity, 70%) with **Okapi BM25** lexical ranking (30%), followed by **bigram phrase overlap** and **query term coverage** reranking with inline `[1]` source citations and side-by-side document comparison.

### 3. 6-Phase Offline Tactical Map & GPS Intelligence
* **Live GPS Telemetry HUD (`static/map-intelligence.js`):** Real-time Latitude, Longitude, Accuracy, Altitude, Speed, Compass Heading, North-Up/Heading-Up toggle, and 1-click Coordinate Copy.
* **GPS Track Recorder & GPX Export (`app/map_store.py`):** Record live paths on Leaflet, compute distance/duration/average & max speed, persist to local SQLite (`data/map_store.db`), replay, and export standard **`.gpx`**.
* **Offline Area POI Manager:** One-time online download of real OpenStreetMap hospitals, clinics, pharmacies, shelters, police, fire stations, drinking water, groceries, and fuel via Photon API into `data/map_poi/emergency_facilities.json` for 100% offline Haversine routing.
* **Field & Survival Intelligence:** Categorized Waypoint Manager (9 types + **GeoJSON** export), Structured Hazard Zones (Flood, Fire, Road Closure, Landslide, Restricted with severity & radius), Personal Geographic Field Notebook, Route History (with GPX export), and **Grounded Map AI**.

### 4. 7-Language Offline Translation & Neural Voice
* **7 Supported Languages:** **English**, **Tamil (தமிழ்)**, **Hindi (हिन्दी)**, **Telugu (తెలుగు)**, **Malayalam (മലയാളം)**, **Japanese (日本語)**, and **Mandarin Chinese (中文)**.
* **Offline Speech-to-Text (`app/voice.py`):** Local **Faster-Whisper (INT8)** with Silero VAD and automatic language detection.
* **100% Offline Neural Female TTS:**
  * **Piper VITS ONNX (`models/tts/`):** Natural female neural voices for English (`amy`), Hindi (`priyamvada`), Telugu (`maya`), Malayalam (`meera`), and Mandarin (`huayan`).
  * **Kokoro ONNX v1.0 (`jf_nezumi` + `pykakasi`):** Expressive 24 kHz Japanese anime female voice running 100% offline.
  * **Auto-Speak Mode:** Automatically speaks translated output aloud in the target language.

### 5. Off-Grid Disaster & Survival Hub
* Preloaded offline trauma/first-aid, water purification, foraging, 12V battery/solar, and radio frequency protocols (`data/survival_vault/`).
* Built-in Water & Calorie Ration Calculator, Solar & Battery Energy Budgeter, 750 Hz Audio + Optical Strobe **SOS Morse Beacon**, and **Local Wi-Fi Mesh Bulletin Board** (`--lan`).

### 6. 3D Neural Pipeline & Architecture Graph
* Live Server-Sent Events (`app/events.py`) 3D dual-hemisphere neural graph (`static/brain.js`) visualizing real active backend nodes (`Hardware`, `Model loader`, `Task router`, `Memory`, `Embedder`, `Vector index`, `Retriever`, `Survival vault`, `Map Intel`, `Translator`, `Local LLM`, `Output`) with k-NN + BFS animated telemetry pulses and clickable **Node Telemetry Inspector**.

### 7. Security, Privacy & Local Memory
* **Local Memory (`app/memory.py`):** Conversation persistence, long-term facts, and project memory searchable via **TF-IDF cosine similarity**, with **SHA-256 + Fernet (AES-128-CBC + HMAC)** encrypted export/import.
* **Privacy Center (`app/security.py`):** Local PIN session lock, audit log, and scoped data wipe.

---

## Quick Start

### Windows / Linux / macOS (Desktop & USB Pendrive)
```bash
# 1. Install Python dependencies
pip install -r requirements.txt

# 2. (Optional) Download 100% offline female neural TTS voices into models/tts/
python download_tts_voices.py

# 3. Ensure Ollama is running with at least one local model (e.g. gemma3:latest or qwen3:14b)
ollama pull gemma3:latest

# 4. Launch CK Labs Nomad
python app.py
# Or on Windows USB Pendrive:
START.bat
```
Open **http://127.0.0.1:8501** in your browser.

### Android (Termux — 100% Offline on Phone)
```bash
# One-time setup in Termux (arm64-v8a)
bash android/termux_setup.sh

# Launch local llama-server + FastAPI UI
bash android/start_android.sh

# Fast update from USB pendrive / internal storage
bash android/sync_from_pendrive.sh /sdcard/minorproject
```
Tap Chrome/Edge menu → **Add to Home Screen** to run CK Labs Nomad as a full-screen standalone PWA.

---

## Project Structure

```text
CK_labs-nomad/
├── app/
│   ├── main.py              # FastAPI backend, streaming chat, RAG & POI sync endpoints
│   ├── llm.py               # Ollama / llama-server streaming inference & task tuning
│   ├── context_router.py    # Unified offline intent & context grounding engine
│   ├── rag.py               # Hybrid Dense Vector + Okapi BM25 + Reranking RAG
│   ├── map_store.py         # SQLite geospatial store (tracks, waypoints, hazards, notes, GPX/GeoJSON)
│   ├── map_routes.py        # Map Intelligence & Area Analysis REST API
│   ├── hw_detect.py         # Cross-platform CPU, RAM, disk & GPU detection
│   ├── model_select.py      # VRAM-first hardware-aware model & context selector
│   ├── voice.py             # Faster-Whisper STT + Piper & Kokoro ONNX offline neural TTS
│   ├── memory.py            # Local conversations, facts, projects & Fernet encryption
│   ├── research.py          # Dual-mode Offline Research Vault & optional Live Web Search
│   ├── security.py          # PIN session lock & local audit log
│   └── events.py            # Real-time SSE telemetry bus for the 3D Neural Graph
├── templates/index.html     # Glassmorphism dark UI, Markdown renderer & PWA shell
├── static/
│   ├── survival-map.js      # Offline-first Leaflet tactical map & routing
│   ├── map-intelligence.js  # GPS HUD, track recorder, hazards, waypoints & right panel
│   ├── brain.js             # 3D Dual-Hemisphere Neural Pipeline Visualizer
│   └── manifest.json        # Android standalone PWA manifest
├── android/                 # Termux setup, mobile launcher & pendrive sync scripts
├── config/models.json       # Model tiers & offline catalog
├── data/
│   ├── map_poi/             # Offline emergency facilities database
│   └── survival_vault/      # Preloaded offline disaster & survival manuals
├── tests/                   # Pytest unit & integration test suite (29 tests)
├── download_tts_voices.py   # Offline female Piper neural voice downloader
└── app.py                   # Quick launcher
```

---

## Running Tests

```bash
pytest -v tests/
```
Covers hardware detection, model selection across 9 simulated devices, hybrid BM25/RAG, unified context router, SQLite map intelligence + GPX/GeoJSON export, voice TTS, memory encryption, and security endpoints (**29/29 passing**).

---

## License & Credits
Developed by **[Chandu AI Lab Works (CK Labs)](https://github.com/CHANDRAJIT-KAMALAKKANNAN-CK-LABS)**. Built for 100% private, resilient, off-grid AI computing.
