"""download_tts_voices.py - Download 100% offline female neural Piper TTS voices into models/tts/."""
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TTS_DIR = ROOT / "models" / "tts"
TTS_DIR.mkdir(parents=True, exist_ok=True)

# High-quality female neural voices (100% offline .onnx)
FEMALE_VOICES = {
    "en": "en_US-amy-medium",
    "hi": "hi_IN-priyamvada-medium",
    "te": "te_IN-maya-medium",
    "ml": "ml_IN-meera-medium",
    "zh": "zh_CN-huayan-medium",
    "ja": "ja_JP-hi_fi_captain-medium",
}

BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"


def main():
    print("Fetching Piper voices catalog...")
    catalog = json.loads(
        urllib.request.urlopen("https://huggingface.co/rhasspy/piper-voices/raw/main/voices.json", timeout=20).read().decode("utf-8")
    )
    for lang, key in FEMALE_VOICES.items():
        info = catalog.get(key)
        if not info:
            print(f"[SKIP] {lang}: {key} not found in catalog")
            continue
        lang_dir = TTS_DIR / lang
        lang_dir.mkdir(parents=True, exist_ok=True)
        for rel_path in info.get("files", {}):
            if not (rel_path.endswith(".onnx") or rel_path.endswith(".onnx.json")):
                continue
            dest = lang_dir / Path(rel_path).name
            if dest.exists() and dest.stat().st_size > 100:
                print(f"[OK] Already downloaded: {dest.name}")
                continue
            url = BASE + rel_path
            print(f"[DL] {lang} -> {dest.name} ...")
            req = urllib.request.Request(url, headers={"User-Agent": "ChanduAILab/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
            print(f"[DONE] {dest.name} ({dest.stat().st_size / (1024*1024):.1f} MB)")
    print("All offline female neural voices ready in models/tts/!")


if __name__ == "__main__":
    main()
