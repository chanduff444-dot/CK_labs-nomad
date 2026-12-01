# Chandu AI Lab – Portable Offline AI Assistant
### USB Pendrive Edition  ·  100% Private  ·  No Internet on Target PC

---

## 🎯 How it works

You run **one setup script once** on your own PC (internet needed). It downloads everything — Python, Ollama, and AI models — **directly onto the pendrive**. After that, on **any other Windows PC**, you just plug in the pendrive and double-click `START.bat`. Nothing needs to be installed on the target machine.

```
YOUR PC (internet needed, once)        OTHER PERSON'S PC (no internet, ever)
─────────────────────────────          ──────────────────────────────────────
Run SETUP_ONCE.bat                     Plug in pendrive
  ↓ Downloads Python 3.11              Double-click START.bat
  ↓ Downloads Ollama                     ↓ Ollama starts from pendrive
  ↓ Downloads AI model (gemma3:4b)       ↓ Python starts from pendrive
  ↓ Installs pip packages                ↓ Browser opens automatically
Everything stored on pendrive ✓          Use the AI assistant ✓
```

---

## 📁 Pendrive Folder Structure (after setup)

```
PENDRIVE/
├── START.bat                   ← ★ Double-click on any Windows PC to start
├── START.sh                    ←   For Linux / macOS
├── SETUP_ONCE.bat              ←   Run once on YOUR PC (needs internet)
├── SETUP_ONCE.sh               ←   Linux/macOS version of setup
│
├── app/                        ← Python backend (FastAPI)
│   ├── launcher.py             ← Main entry: detects HW, starts Ollama, starts UI
│   ├── main.py                 ← REST API endpoints (/chat /translate /summarize)
│   ├── llm.py                  ← Streaming inference via Ollama
│   ├── hw_detect.py            ← CPU/RAM/GPU detection
│   ├── model_select.py         ← Auto selects best model tier for this PC
│   └── rag.py                  ← Offline document Q&A (RAG + citations)
│
├── templates/
│   └── index.html              ← Full UI (dark theme, no CDN, no internet)
│
├── config/
│   └── models.json             ← Model catalogue + list of installed models
│
├── runtime/                    ← ★ Everything downloaded by SETUP_ONCE.bat
│   ├── python/                 ← Portable Python 3.11 (no system install needed)
│   │   ├── python.exe
│   │   ├── Scripts/pip.exe
│   │   └── Lib/site-packages/  ← fastapi, uvicorn, numpy, sentence-transformers ...
│   └── ollama/
│       └── ollama.exe          ← Ollama binary (no system install needed)
│
├── models/
│   └── ollama/                 ← ★ AI model files (downloaded by SETUP_ONCE.bat)
│       └── models/             ← Ollama reads from here via OLLAMA_MODELS env var
│           ├── manifests/      ← Model metadata
│           └── blobs/          ← Actual model weights (2–9 GB per model)
│
├── data/
│   ├── uploads/                ← Documents uploaded by user for RAG
│   ├── survival_vault/         ← ★ Preloaded offline emergency & disaster handbooks
│   ├── bulletin.json           ← Off-grid local community mesh bulletin board
│   └── last_run.json           ← Hardware/model info from last launch
└── index_store/                ← RAG vector index (built locally)
```

---

## 🚨 Off-Grid Disaster & Survival Command Center

Chandu AI Lab includes a built-in **Survival Hub** that operates completely offline when telecommunications, internet, and municipal power are down:

1. **Emergency AI Triage Assistant**: Direct, life-saving triage instructions (tourniquets, CPR, shock, burns, hypothermia, ORS formula, and wild edible plant testing).
2. **Water & Food Ration Calculator**: Computes required drinking, cooking, and sanitation water plus calorie burn based on group size, days, climate, and exertion.
3. **Solar & Battery Energy Budgeter**: Calculates daily Watt-hours generated, battery autonomy in hours, and net energy balance for laptops, radios, and phones.
4. **Optical & Audio Morse SOS Beacon**: Plays standard 750Hz audio Morse code beeps and triggers a full-screen white/black optical flashing strobe for emergency signaling.
5. **Emergency Radio Frequency Directory**: Instant offline guide for Marine VHF Ch 16, Aviation Guard 121.5, Amateur HAM 2m/70cm, CB Ch 9/19, and NOAA weather channels.
6. **Off-Grid Wi-Fi Mesh Bulletin Board**: Allows any smartphone connected to the laptop's Wi-Fi hotspot to post and read local emergency notes and coordinate supplies without internet.
7. **Preloaded Survival Vault**: Searchable field manual stored on the USB drive.

---

## 🚀 Step-by-Step Setup (Do This Once)

### Step 1 — Run setup on YOUR PC (internet required, one time only)

**Windows:**
```
Double-click  SETUP_ONCE.bat
```

**Linux/macOS:**
```bash
chmod +x SETUP_ONCE.sh
./SETUP_ONCE.sh
```

The script will:
1. Download **Python 3.11 embeddable** (no admin rights needed) → `runtime/python/`
2. Install **pip** into that Python
3. Install all Python packages (fastapi, uvicorn, sentence-transformers, etc.)
4. Download **Ollama portable binary** → `runtime/ollama/`
5. Pull **gemma3:4b** AI model (~2.5 GB) → `models/ollama/`
6. Optionally pull a second model (mistral, llama3, qwen3:14b)

> **Estimated download size:** ~3.5 GB minimum (Python + Ollama + gemma3:4b)
> **Time:** 10–30 minutes depending on internet speed

### Step 2 — Use on any other Windows PC (no internet needed)

```
1. Plug in the pendrive
2. Double-click  START.bat
3. Browser opens automatically → http://127.0.0.1:8501
4. Start chatting!
```

### Step 3 (Optional) — Mobile OTG Setup (Use on Android without a PC)

1. Double-click **`DOWNLOAD_MOBILE_MODELS.bat`** on your PC while online.
2. It downloads mobile GGUF models into `models/mobile_gguf/` and the Android runner APK into `android/`.
3. To use on mobile:
   - Plug the pendrive into your Android phone via Type-C OTG.
   - Install `android/PocketPal-AI.apk`.
   - Open the app, select **Load Model** and choose the GGUF file from your pendrive!


---

## 🧠 AI Features

| Feature | Description |
|---|---|
| **Chat** | Multi-turn conversations with memory, code help, reasoning |
| **Translate** | English ⇄ Tamil — swap button, tone-preserving |
| **Summarize** | Bullet-point digest of any text, article or notes |
| **Ask Documents** | Upload TXT/MD/CSV files → ask questions → cited answers |
| **Export answers** | Save assistant responses or fenced code blocks as files; export responses to DOCX |
| **Image generation** | Generate and download images through a local AUTOMATIC1111 Stable Diffusion WebUI |

After an assistant response, use **⬇ File** to save its code or text, or **📝 DOCX** to create a Word document. To generate an image, enter an image prompt and select **🎨** beside the composer. Image generation needs AUTOMATIC1111 WebUI running locally with its API enabled (default `http://127.0.0.1:7860`); set `IMAGE_GEN_URL` if it runs on another local address. The chat and document export work without this optional image service.

---

## 🔧 Hardware Tier Auto-Select

When you plug in on a new PC, the launcher detects the hardware and automatically picks the best model:

| Tier | RAM | Cores | Model Used |
|---|---|---|---|
| **Light** | < 8 GB | < 4 | gemma3:4b (fastest) |
| **Standard** | 8–16 GB | 4–8 | mistral:latest |
| **High** | 16+ GB | 8+ | qwen3:14b (best quality) |

The model can also be changed manually from the chip selector in the UI.

---

## 📦 Recommended Pendrive

| Spec | Minimum | Recommended |
|---|---|---|
| Capacity | 8 GB (gemma3 only) | 32 GB (multiple models) |
| Speed | USB 3.0 | USB 3.1 Gen 2 |
| Format | exFAT | exFAT (cross-platform) |

> **Tip:** A fast USB 3.1 drive loads the model significantly faster.
> Model load time: ~20–90 seconds depending on drive speed.

---

## 🌐 Port Reference

| Service | Port | Purpose |
|---|---|---|
| Ollama LLM engine | 11434 | Model inference (started from pendrive) |
| FastAPI backend | 8501 | REST API + serves the UI |

---

## 🛠 Advanced Options

```bat
REM Force a specific model tier
START.bat --tier small

REM Share with phones on the same Wi-Fi (no internet, just local network)
START.bat --lan

REM Use a different UI port
START.bat --port 9000
```

---

## ❓ Troubleshooting

| Problem | Fix |
|---|---|
| "Python not found" | Run `SETUP_ONCE.bat` first |
| "Ollama not reachable" | `START.bat` starts Ollama automatically — wait 10–15 seconds |
| Model not responding | Check `models/ollama/` has model files; run setup again |
| Browser not opening | Manually go to `http://127.0.0.1:8501` |
| Slow first response | Normal — USB drive loads model into RAM (20–90 sec first time) |
| exFAT permission error (Linux) | Script auto-copies Ollama to `/tmp` — handled automatically |
