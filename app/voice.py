"""voice.py - Offline speech-to-text and text-to-speech for Chandu AI Lab.
Supports English & Tamil speech recognition via faster-whisper and voice synthesis via local TTS.
"""
import io
import os
import shutil
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("PORTABLE_ROOT", str(HERE.parent)))
AUDIO_DIR = ROOT / "data" / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)

_whisper_lock = threading.Lock()
_whisper_model = None

_tts_lock = threading.Lock()
_tts_engine = None

def get_whisper_model(model_size="base"):
    """Load or return cached faster-whisper model."""
    global _whisper_model
    if _whisper_model is None:
        with _whisper_lock:
            if _whisper_model is None:
                try:
                    from faster_whisper import WhisperModel
                    # Check if local model exists in models/whisper, else load model_size with cpu/int8
                    local_dir = ROOT / "models" / "whisper" / model_size
                    model_path = str(local_dir) if local_dir.exists() else model_size
                    _whisper_model = WhisperModel(model_path, device="cpu", compute_type="int8")
                except Exception as e:
                    print(f"[VOICE] Error loading faster-whisper: {e}")
                    return None
    return _whisper_model

def transcribe_audio_file(audio_path: str, language: str = None) -> dict:
    """
    Transcribes audio file to text.
    language: 'en' for English, 'ta' for Tamil, None for auto-detect.
    """
    model = get_whisper_model()
    if model is None:
        return {"error": "Whisper STT model not loaded", "text": "", "language": "en"}
    
    try:
        segments, info = model.transcribe(
            audio_path,
            language=language if language and language != "auto" else None,
            beam_size=5,
            vad_filter=True
        )
        text = " ".join([seg.text.strip() for seg in segments]).strip()
        detected_lang = info.language if hasattr(info, "language") else (language or "en")
        prob = round(info.language_probability, 2) if hasattr(info, "language_probability") else 1.0
        return {
            "text": text,
            "language": detected_lang,
            "probability": prob,
            "duration": round(info.duration, 2) if hasattr(info, "duration") else 0
        }
    except Exception as e:
        return {"error": str(e), "text": "", "language": language or "en"}

_SAPI_LANG_KEYS = {
    "ta": ("pallavi", "tamil", "ta-in"),
    "hi": ("kalpana", "swara", "hindi", "hemant", "hi-in"),
    "te": ("shruti", "chitra", "telugu", "te-in"),
    "ml": ("sobhana", "malayalam", "ml-in"),
    "ja": ("haruka", "ayumi", "nanami", "japanese", "ja-jp"),
    "zh": ("huihui", "yaoyao", "xiaoxiao", "chinese", "mandarin", "zh-cn"),
    "en": ("zira", "aria", "jenny", "female", "english", "david", "en-us"),
}

TTS_MODELS_DIR = ROOT / "models" / "tts"
_piper_cache = {}
_piper_lock = threading.Lock()
_kokoro_ja = None
_kokoro_ja_g2p = None
_kokoro_lock = threading.Lock()


def _has_kokoro_ja() -> bool:
    d = TTS_MODELS_DIR / "ja_kokoro"
    return (d / "kokoro-v1.0.int8.onnx").exists() and (d / "voices-v1.0.bin").exists()


def _synthesize_japanese_anime(text: str, out_path: Path) -> bool:
    """Synthesize Japanese speech 100% offline with Kokoro anime girl voice (jf_nezumi, 24 kHz)."""
    global _kokoro_ja, _kokoro_ja_g2p
    if not _has_kokoro_ja():
        return False
    try:
        from kokoro_onnx import Kokoro
        import soundfile as sf

        d = TTS_MODELS_DIR / "ja_kokoro"
        with _kokoro_lock:
            if _kokoro_ja is None:
                _kokoro_ja = Kokoro(str(d / "kokoro-v1.0.int8.onnx"), str(d / "voices-v1.0.bin"))
            # Convert Kanji -> Hiragana offline via pykakasi for crisp, accurate Japanese pronunciation
            clean_ja = text[:500]
            try:
                if _kokoro_ja_g2p is None:
                    import pykakasi
                    _kokoro_ja_g2p = pykakasi.kakasi()
                converted = "".join(item.get("hira") or item.get("orig", "") for item in _kokoro_ja_g2p.convert(clean_ja))
                if converted.strip():
                    clean_ja = converted
            except Exception:
                pass
            samples, sr = _kokoro_ja.create(clean_ja, voice="jf_nezumi", speed=1.02, lang="ja")
            sf.write(str(out_path), samples, sr)
        return out_path.exists() and out_path.stat().st_size > 400
    except Exception as e:
        print(f"[VOICE] Kokoro Japanese anime TTS error: {e}")
        return False


def _find_piper_model(short_lang: str) -> Path | None:
    """Return path to local offline Piper .onnx voice model for *short_lang*, if downloaded."""
    lang_dir = TTS_MODELS_DIR / short_lang
    if lang_dir.is_dir():
        for p in sorted(lang_dir.glob("*.onnx")):
            if p.stat().st_size > 1_000_000:
                return p
    return None


def _synthesize_piper(text: str, short_lang: str, out_path: Path) -> bool:
    """Synthesize speech 100% offline using local Piper neural female voice."""
    onnx_path = _find_piper_model(short_lang)
    if not onnx_path:
        return False
    try:
        import wave
        from piper.voice import PiperVoice

        with _piper_lock:
            voice_obj = _piper_cache.get(str(onnx_path))
            if voice_obj is None:
                voice_obj = PiperVoice.load(str(onnx_path))
                _piper_cache[str(onnx_path)] = voice_obj
            with wave.open(str(out_path), "wb") as wf:
                voice_obj.synthesize_wav(text[:600], wf)
        return out_path.exists() and out_path.stat().st_size > 400
    except Exception as e:
        print(f"[VOICE] Piper TTS error for {short_lang}: {e}")
        return False


def has_sapi_voice(language: str = "en") -> bool:
    """Return True if a Windows SAPI voice matching *language* is installed locally."""
    try:
        import pyttsx3
        keys = _SAPI_LANG_KEYS.get((language or "en").lower()[:2], _SAPI_LANG_KEYS["en"])
        with _tts_lock:
            engine = pyttsx3.init()
            for v in engine.getProperty("voices"):
                vname = (v.name or "").lower()
                if any(k in vname for k in keys):
                    return True
    except Exception:
        pass
    return False


def has_offline_voice(language: str = "en") -> bool:
    """Return True if a local Kokoro (JA), Piper neural model, or Windows SAPI voice exists for *language*."""
    short_lang = (language or "en").lower().strip().split("-")[0]
    if short_lang == "ja" and _has_kokoro_ja():
        return True
    return bool(_find_piper_model(short_lang)) or has_sapi_voice(short_lang)


def text_to_speech(text: str, language: str = "en") -> str:
    """
    Synthesize text to speech audio file:
      1. Local offline Kokoro Japanese anime girl voice (jf_nezumi) for Japanese (ja)
      2. Local offline Piper neural female voice (models/tts/<lang>/*.onnx) — 100% offline!
      3. Online gTTS fallback if no local Piper/SAPI voice exists for that language (e.g. Tamil)
      4. Offline Windows SAPI (pyttsx3, preferring female voices like Zira)
    """
    global _tts_engine
    import uuid

    lang_code = (language or "en").lower().strip()
    short_lang = lang_code.split("-")[0]

    # 1. Local 100% offline Japanese anime girl voice (Kokoro jf_nezumi)
    wav_name = f"tts_{uuid.uuid4().hex[:8]}.wav"
    wav_path = AUDIO_DIR / wav_name
    if short_lang == "ja" and _synthesize_japanese_anime(text, wav_path):
        return f"/api/voice/audio/{wav_name}"

    # 2. Local 100% offline Piper neural female voice (works identically online & offline!)
    if _synthesize_piper(text, short_lang, wav_path):
        return f"/api/voice/audio/{wav_name}"

    # 2. If non-English language has NO local Piper or Windows SAPI voice, try gTTS (when online)
    if short_lang != "en" and not has_sapi_voice(short_lang):
        try:
            from gtts import gTTS
            gtts_lang_map = {
                "te": "te",
                "ml": "ml",
                "ta": "ta",
                "hi": "hi",
                "ja": "ja",
                "zh": "zh-CN",
                "ur": "ur",
            }
            g_lang = gtts_lang_map.get(short_lang, short_lang)
            mp3_name = f"tts_{uuid.uuid4().hex[:8]}.mp3"
            mp3_path = AUDIO_DIR / mp3_name
            gTTS(text=text[:500], lang=g_lang, slow=False).save(str(mp3_path))
            if mp3_path.exists() and mp3_path.stat().st_size > 200:
                return f"/api/voice/audio/{mp3_name}"
        except Exception as e:
            print(f"[VOICE] gTTS fallback skipped (likely offline): {e}")

    # 3. Offline Windows SAPI (pyttsx3 — prefer female voice like Zira first)
    filename = f"tts_{uuid.uuid4().hex[:8]}.wav"
    out_path = AUDIO_DIR / filename

    try:
        import pyttsx3
        with _tts_lock:
            engine = pyttsx3.init()
            voices = engine.getProperty("voices")

            keys = _SAPI_LANG_KEYS.get(short_lang, _SAPI_LANG_KEYS["en"])
            chosen = None
            for k in keys:
                for v in voices:
                    if k in (v.name or "").lower():
                        chosen = v.id
                        break
                if chosen:
                    break
            if chosen:
                engine.setProperty("voice", chosen)

            engine.setProperty("rate", 165)
            engine.save_to_file(text, str(out_path))
            engine.runAndWait()

        return f"/api/voice/audio/{filename}"
    except Exception as e:
        print(f"[VOICE] TTS error: {e}")
        return ""
