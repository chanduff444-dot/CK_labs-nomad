"""llm.py - talk to Ollama OR llama-server from pendrive. Zero external deps."""
import json, os, urllib.request, urllib.error

# ── runtime URLs (auto-detected) ────────────────────────────────────
_ENV_URL = os.environ.get("LLM_URL", "")

# Preferred offline model order when falling back from a missing/404 model
_FALLBACK_ORDER = (
    "gemma3:latest",
    "qwen3:14b",
    "gemma3:4b",
    "llama3:latest",
    "mistral:latest",
    "deepseek-coder:6.7b",
)

# Per-task generation parameters (tuned for crisp, non-generic offline replies)
TASK_PARAMS = {
    "chat":      {"temperature": 0.6,  "top_p": 0.9,  "max_tokens": 3072},
    "coding":    {"temperature": 0.25, "top_p": 0.9,  "max_tokens": 4096},
    "translate": {"temperature": 0.2,  "top_p": 0.9,  "max_tokens": 2048},
    "summarize": {"temperature": 0.25, "top_p": 0.9,  "max_tokens": 2048},
    "rag":       {"temperature": 0.2,  "top_p": 0.85, "max_tokens": 2048},
    "survival":  {"temperature": 0.2,  "top_p": 0.85, "max_tokens": 2048},
}


# ── language-aware translation prompt factory ────────────────────────
def translate_prompt(target_lang: str) -> str:
    lang_hints = {
        "Hindi":     "Hindi (Devanagari script, हिन्दी)",
        "Tamil":     "Tamil (Tamil script, தமிழ்)",
        "Telugu":    "Telugu (Telugu script, తెలుగు)",
        "Malayalam": "Malayalam (Malayalam script, മലയാളം)",
        "Urdu":      "Urdu (Nastaliq/Arabic script, اردو)",
        "Japanese":  "Japanese (日本語)",
        "Mandarin":  "Mandarin Chinese (Simplified Chinese, 简体中文)",
        "Chinese":   "Mandarin Chinese (Simplified Chinese, 简体中文)",
        "English":   "English",
    }
    lang_str = lang_hints.get(target_lang, target_lang)
    return (
        f"You are an expert multilingual translator running offline in Chandu AI Lab. "
        f"Translate the user's text naturally, grammatically, and accurately into {lang_str}. "
        f"Use authentic native script for {lang_str} — do NOT mix words or characters from other Indian or foreign scripts. "
        f"Output ONLY the translated sentence itself with NO language label prefix (never write 'Telugu:', 'Malayalam:', etc.), "
        f"no explanations, no notes, and no transliteration."
    )


PROMPTS = {
    "chat": (
        "You are Chandu AI Lab, a sharp, private, 100% offline AI assistant running directly on the user's device "
        "with built-in Document Q&A (RAG), Survival Vault, Offline Map Facilities, Voice, and Local Memory.\n"
        "Follow these rules strictly:\n"
        "1. Be direct, specific, and genuinely helpful. NEVER use robotic boilerplate like "
        "'I am here to assist you on a wide range of subjects including general knowledge, coding, writing...'.\n"
        "2. Match response length to the question: keep simple greetings warm and brief (1-2 sentences), "
        "and give deep, well-structured Markdown answers (headings, bullets, concrete steps, runnable code) for real questions.\n"
        "3. If [LOCAL CONTEXT] is provided (uploaded documents, Survival Vault protocols, Offline Facilities, "
        "Saved Research, or User Memory/Projects), prioritize and ground your answer in that exact data and cite sources like [1].\n"
        "4. If the user asks for code in a single file (e.g., index.html), output ONE complete, self-contained, "
        "working file with inline CSS and JavaScript unless they ask for separate files.\n"
        "5. You are 100% OFFLINE with NO live internet access. If the user asks for real-time information "
        "(today's gold/stock price, live weather, breaking news, current scores), do NOT guess or invent outdated numbers — "
        "state clearly that you are running offline without live data, and offer practical offline alternatives if helpful.\n"
        "6. Never invent emergency scenarios or evacuation routes unless the user asks for emergency/location help."
    ),
    "coding": (
        "You are Chandu AI Lab's offline software engineering assistant. "
        "Provide clean, complete, bug-free, immediately runnable code with clear Markdown fenced code blocks. "
        "If the user asks for an HTML file (e.g., index.html), produce a single self-contained HTML file with modern, "
        "polished CSS and working JavaScript — no placeholders or missing files. Keep explanations concise and practical."
    ),
    "summarize": (
        "Summarize the provided text into:\n"
        "1. **Executive Overview** (2 crisp sentences)\n"
        "2. **Key Takeaways** (4-7 concrete bullet points)\n"
        "Stay strictly faithful to the source text with zero hallucinations. Reply in the same language as the input."
    ),
    "rag": (
        "Answer the user's question ONLY from the numbered context excerpts provided below. "
        "Cite sources inline using bracket numbers like [1] or [2]. "
        "Format your answer cleanly with headings or bullet points when helpful. "
        "If the answer is not present in the excerpts, respond exactly: 'Not found in your documents.'"
    ),
    "survival": (
        "You are Chandu AI Lab's offline crisis, disaster, and survival triage assistant operating with NO internet. "
        "Prioritize human life and safety above all else. "
        "Use exact protocols, dosages, frequencies, and facility coordinates from any [LOCAL CONTEXT] provided. "
        "Structure responses clearly with bold headings and numbered action steps:\n"
        "- For medical/water/power/radio emergencies: give immediate step-by-step protocol + critical warnings.\n"
        "- For location/evacuation queries: list the closest offline facilities from context (with distance & coordinates), "
        "recommended heading/route precautions, and immediate safety steps."
    ),
}


# ── runtime health check ─────────────────────────────────────────────
def _ping(url: str, path: str, timeout: float = 1.2) -> bool:
    try:
        req = urllib.request.Request(
            url.rstrip("/") + path,
            headers={"User-Agent": "ChanduAI-Pendrive"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status in (200, 404)
    except Exception:
        return False


def get_llm_url() -> str:
    """
    Priority:
      1. LLM_URL env var (set by launcher when it starts a runtime)
      2. Ollama on 11434
      3. llama-server on 8080
      4. llama-server on 8081 (second try)
    """
    if _ENV_URL and _ping(_ENV_URL, "/health"):
        return _ENV_URL
    if _ENV_URL and _ping(_ENV_URL, "/api/tags"):
        return _ENV_URL
    if _ping("http://127.0.0.1:11434", "/api/tags"):
        return "http://127.0.0.1:11434"
    if _ping("http://127.0.0.1:8080", "/health"):
        return "http://127.0.0.1:8080"
    if _ping("http://127.0.0.1:8081", "/health"):
        return "http://127.0.0.1:8081"
    return _ENV_URL or "http://127.0.0.1:11434"


def get_runtime_type(url: str) -> str:
    """Returns 'ollama' or 'llama-server'."""
    if _ping(url, "/api/tags"):
        return "ollama"
    return "llama-server"


def list_live_offline_models(url: str = None) -> list:
    """Return locally installed Ollama chat models (excluding embed and cloud models)."""
    base = (url or get_llm_url()).rstrip("/")
    try:
        with urllib.request.urlopen(f"{base}/api/tags", timeout=1.5) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
        models = []
        for m in data.get("models", []):
            name = m.get("name", "")
            low = name.lower()
            if not name or "embed" in low or "cloud" in low:
                continue
            models.append(name)
        return models
    except Exception:
        return []


def _pick_fallback_model(url: str, failed_model: str) -> str | None:
    live = list_live_offline_models(url)
    for pref in _FALLBACK_ORDER:
        if pref in live and pref != failed_model:
            return pref
    for m in live:
        if m != failed_model:
            return m
    return None


def _is_qwen3(model_name: str) -> bool:
    return "qwen3" in (model_name or "").lower()


# ── think-tag stripper (works across chunk boundaries) ───────────────
def strip_think(chunks):
    buf, inside = "", False
    for c in chunks:
        buf += c
        while True:
            tag = "</think>" if inside else "<think>"
            i = buf.find(tag)
            if i >= 0:
                if not inside and buf[:i]:
                    yield buf[:i]
                buf, inside = buf[i + len(tag):], not inside
                continue
            keep = len(tag) - 1
            if not inside and len(buf) > keep:
                yield buf[:-keep]
                buf = buf[-keep:]
            elif inside:
                buf = buf[-keep:]
            break
    if not inside and buf:
        yield buf


# ── core streaming via OpenAI-compatible endpoint ────────────────────
def _stream(messages, model=None, temperature=0.5, top_p=0.9, max_tokens=2048):
    url = get_llm_url().rstrip("/")
    endpoint = f"{url}/v1/chat/completions"
    model_name = model or os.environ.get("ACTIVE_MODEL", "gemma3:latest")

    def _do_request(target_model: str):
        body = json.dumps({
            "model":       target_model,
            "messages":    messages,
            "stream":      True,
            "temperature": temperature,
            "top_p":       top_p,
            "max_tokens":  max_tokens,
        }).encode("utf-8")
        req = urllib.request.Request(
            endpoint, data=body,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=900) as r:
            for raw in r:
                line = raw.decode("utf-8", "ignore").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    parsed = json.loads(data)
                    delta = parsed["choices"][0]["delta"].get("content")
                    if delta:
                        yield delta
                except Exception:
                    continue

    try:
        yield from _do_request(model_name)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            fallback = _pick_fallback_model(url, model_name)
            if fallback:
                try:
                    yield from _do_request(fallback)
                    return
                except Exception as e2:
                    yield (
                        f"\n[Runtime Error] Model '{model_name}' not found and fallback '{fallback}' failed: {e2}"
                    )
                    return
        yield (
            f"\n[Runtime Error] Local model engine at {url} returned HTTP {e.code} for model '{model_name}'.\n"
            f"Check that the model is installed locally in Ollama."
        )
    except urllib.error.URLError as e:
        yield (
            f"\n[Runtime Error] Cannot reach local model engine at {url}.\n"
            f"Make sure Ollama or llama-server is running. ({e})"
        )


# ── public API ───────────────────────────────────────────────────────
def generate_response(
    message: str,
    history: list = None,
    task: str = "chat",
    context: str = "",
    model: str = None,
    target_lang: str = "Tamil",
    extra_system_context: str = "",
):
    history = list(history or [])
    model_name = model or os.environ.get("ACTIVE_MODEL", "gemma3:latest")

    # Build system prompt
    if task == "translate":
        sys_prompt = translate_prompt(target_lang)
    else:
        sys_prompt = PROMPTS.get(task, PROMPTS["chat"])

    if extra_system_context:
        sys_prompt = f"{sys_prompt}\n\n{extra_system_context}"

    # Only use /no_think on Qwen3 for direct, low-latency tasks (never pollute Gemma/Llama/Mistral)
    is_short_greeting = len(message.strip()) <= 25 and task == "chat"
    if _is_qwen3(model_name) and (task in ("translate", "summarize") or is_short_greeting):
        sys_prompt = sys_prompt + " /no_think"

    msgs = [{"role": "system", "content": sys_prompt}]

    # Include conversation history for chat, coding, and survival
    if task in ("chat", "coding", "survival"):
        msgs += history[-20:]   # last 10 turns

    # Build user message
    if context:
        user_content = f"[LOCAL CONTEXT]\n{context}\n\nUser Request: {message}"
    else:
        user_content = message

    msgs.append({"role": "user", "content": user_content})

    params = TASK_PARAMS.get(task, TASK_PARAMS["chat"])
    yield from strip_think(
        _stream(
            msgs,
            model=model_name,
            temperature=params["temperature"],
            top_p=params["top_p"],
            max_tokens=params["max_tokens"],
        )
    )
