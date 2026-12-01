# CK Labs Nomad — Project Description

## Short Repository Description (for GitHub "About" Box)
> Portable 100% offline AI & off-grid field intelligence suite by Chandu AI Lab Works (CK Labs) — local LLMs (Ollama/GGUF), Hybrid RAG, offline GPS tactical map, 7-language neural voice, and disaster survival hub for PC & Android.

## Recommended GitHub Topics / Tags
`offline-ai` `local-llm` `ollama` `llama-cpp` `rag` `fastapi` `leaflet` `offline-maps` `piper-tts` `kokoro-onnx` `faster-whisper` `android-termux` `survival-tech` `privacy-first` `ck-labs`

---

## Executive Summary
**CK Labs Nomad** is a portable, zero-internet AI and field intelligence platform engineered by **[Chandu AI Lab Works (CK Labs)](https://github.com/CHANDRAJIT-KAMALAKKANNAN-CK-LABS)**. Unlike cloud-dependent assistants that fail when networks go down or compromise user privacy, Nomad runs its entire intelligence stack locally on consumer laptops (via USB pendrive) and Android smartphones (via Termux / USB OTG).

## Problem Statement
1. **Connectivity Dependence:** Modern AI assistants, maps, and translation apps stop functioning during disasters, remote travel, or air-gapped work.
2. **Generic Offline Chatbots:** Basic local LLM wrappers lack grounding in local documents, user memory, maps, and emergency protocols — producing vague or hallucinated answers.
3. **Hardware Fragmentation:** Users move between low-RAM laptops, GPU workstations, and Android phones without knowing which quantized model fits safely.

## Solution Architecture
CK Labs Nomad solves these challenges through six tightly integrated offline subsystems:
1. **Hardware-Aware Model Orchestration:** Detects CPU cores, AVX2, RAM, memory pressure, and GPU VRAM to select the best quantized model (`Q4_K_M` / `Q5_K_M`) and dynamic KV-cache context length.
2. **Unified Offline Context Router:** Automatically classifies intent and grounds local LLM prompts with verified context from Hybrid RAG documents, Survival Vault manuals, SQLite Map Intelligence, and local Memory — enforcing strict anti-hallucination guardrails.
3. **Hybrid Document Intelligence (RAG):** Blends dense vector cosine similarity (`all-MiniLM-L6-v2`) with Okapi BM25 lexical scoring and bigram reranking to return cited answers from PDF, DOCX, TXT, MD, and CSV files.
4. **Offline Tactical Map & GPS Intelligence:** Combines Leaflet vector maps, live GPS telemetry, GPX track recording, categorized GeoJSON waypoints, structured hazard zones, personal field notes, and Haversine routing over a pre-synced local SQLite/JSON POI database.
5. **Multilingual Offline Voice & Translation:** Supports 7 languages (English, Tamil, Hindi, Telugu, Malayalam, Japanese, Mandarin) with local Faster-Whisper INT8 STT and offline neural female TTS (Piper VITS ONNX + Kokoro ONNX).
6. **Real-Time Observability:** A 3D dual-hemisphere Neural Pipeline Graph streams live Server-Sent Events (SSE) from every backend stage for transparent debugging and verification of 100% local execution.

## Core Algorithms Used
* **Quantized Transformer Inference:** `Q4_K_M` / `Q5_K_M` GGUF models with task-adaptive temperature & nucleus (`top_p`) sampling.
* **Hybrid RAG:** Dense Cosine Similarity + Okapi BM25 (`k1=1.5, b=0.75`) + Linear Score Fusion ($\alpha=0.7$) + Bigram Overlap & Coverage Reranking.
* **Hardware Optimization:** Multi-factor VRAM-first greedy tier selection + dynamic KV-cache budget sizing.
* **Geospatial Computation:** Haversine great-circle distance, forward azimuth compass bearing, and spatial bounding-box queries.
* **Memory & Security:** TF-IDF cosine search, SHA-256 key derivation, and Fernet (AES-128-CBC + HMAC) authenticated encryption.
* **Speech & Visualization:** Faster-Whisper (Beam Search + Silero VAD), ONNX Neural TTS (VITS / Kokoro), and k-NN + BFS shortest-path telemetry animation.
