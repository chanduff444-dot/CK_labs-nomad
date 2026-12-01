"""
download_models.py - Download Offline AI Models & Mobile APK to Pendrive
Supports PC GGUF models and Mobile (Android OTG) lightweight GGUF models.
Zero external dependencies required (uses built-in Python standard library).
"""

import sys
import os
import json
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# ==============================================================================
# MODEL REPOSITORIES & METADATA
# ==============================================================================

# Mobile-Optimized GGUF Models (Target: Android OTG, low RAM footprint)
MOBILE_MODELS = {
    "llama3.2-1b": {
        "name": "Llama-3.2-1B-Instruct-Q4_K_M.gguf",
        "repo": "bartowski/Llama-3.2-1B-Instruct-GGUF",
        "size_str": "770 MB",
        "desc": "Ultra-fast, lowest RAM usage (~1.2 GB). Perfect for any Android phone.",
        "url": "https://huggingface.co/bartowski/Llama-3.2-1B-Instruct-GGUF/resolve/main/Llama-3.2-1B-Instruct-Q4_K_M.gguf",
    },
    "qwen2.5-1.5b": {
        "name": "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "repo": "Qwen/Qwen2.5-1.5B-Instruct-GGUF",
        "size_str": "1.1 GB",
        "desc": "Top-tier multilingual & regional language support for mobile.",
        "url": "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf",
    },
    "llama3.2-3b": {
        "name": "Llama-3.2-3B-Instruct-Q4_K_M.gguf",
        "repo": "bartowski/Llama-3.2-3B-Instruct-GGUF",
        "size_str": "2.0 GB",
        "desc": "High quality reasoning for phones with 6 GB+ RAM.",
        "url": "https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF/resolve/main/Llama-3.2-3B-Instruct-Q4_K_M.gguf",
    },
}

# Android Repositories to search for APK
ANDROID_REPOS = [
    "a-ghorbani/pocketpal-ai",
    "Vali-98/ChatterUI",
]


# ==============================================================================
# DOWNLOAD HELPER WITH LIVE PROGRESS BAR
# ==============================================================================

def download_with_progress(url: str, dest_path: Path):
    """Download a file with live progress percentage and MB display."""
    if dest_path.exists() and dest_path.stat().st_size > 1_000_000:
        print(f"  [OK] Already exists: {dest_path.name} ({dest_path.stat().st_size / 1e6:.1f} MB)")
        return True

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = dest_path.with_suffix(".part")

    print(f"  Connecting to: {url}")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ChanduAILab/1.0"}
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as response, open(temp_path, "wb") as out_file:
            total_size = response.headers.get("Content-Length")
            total_bytes = int(total_size) if total_size else 0
            downloaded = 0
            chunk_size = 1024 * 512  # 512 KB chunks

            while True:
                chunk = response.read(chunk_size)
                if not chunk:
                    break
                out_file.write(chunk)
                downloaded += len(chunk)

                if total_bytes > 0:
                    pct = (downloaded / total_bytes) * 100
                    mb_cur = downloaded / (1024 * 1024)
                    mb_tot = total_bytes / (1024 * 1024)
                    print(f"\r  Progress: [{pct:5.1f}%] {mb_cur:7.1f} MB / {mb_tot:7.1f} MB", end="", flush=True)
                else:
                    mb_cur = downloaded / (1024 * 1024)
                    print(f"\r  Downloaded: {mb_cur:7.1f} MB", end="", flush=True)

        print()
        if temp_path.exists():
            temp_path.rename(dest_path)
            print(f"  [COMPLETED] Saved to {dest_path.relative_to(ROOT)}")
            return True

    except Exception as e:
        print(f"\n  [ERROR] Download failed: {e}")
        if temp_path.exists():
            temp_path.unlink()
        return False


def resolve_github_apk(repo: str):
    """Query GitHub API to find the exact .apk download URL from the latest release."""
    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    print(f"  Querying latest release from GitHub API: {repo} ...")
    req = urllib.request.Request(
        api_url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ChanduAILab/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            for asset in data.get("assets", []):
                name = asset.get("name", "")
                if name.endswith(".apk") and "debug" not in name.lower():
                    return name, asset.get("browser_download_url")
            # If no non-debug found, take any .apk
            for asset in data.get("assets", []):
                name = asset.get("name", "")
                if name.endswith(".apk"):
                    return name, asset.get("browser_download_url")
    except Exception as e:
        print(f"  [NOTE] Could not auto-resolve from GitHub API ({e})")
    return None, None


# ==============================================================================
# ACTIONS
# ==============================================================================

def download_mobile_models(keys=None):
    """Download mobile GGUF models into models/mobile_gguf/."""
    target_dir = ROOT / "models" / "mobile_gguf"
    selected = keys or list(MOBILE_MODELS.keys())

    print("\n" + "=" * 65)
    print("  DOWNLOADING MOBILE-OPTIMIZED GGUF MODELS (FOR ANDROID OTG)")
    print("  Target folder: models/mobile_gguf/")
    print("=" * 65)

    for key in selected:
        if key in MOBILE_MODELS:
            m = MOBILE_MODELS[key]
            print(f"\n[*] Model: {m['name']} ({m['size_str']})")
            print(f"    Info : {m['desc']}")
            dest = target_dir / m["name"]
            download_with_progress(m["url"], dest)


def download_mobile_apk():
    """Download the offline Android APK into android/ folder."""
    target_dir = ROOT / "android"
    target_dir.mkdir(parents=True, exist_ok=True)
    
    print("\n" + "=" * 65)
    print("  DOWNLOADING OFFLINE ANDROID RUNNER APK")
    print("  Target folder: android/")
    print("=" * 65)

    # 1. Try resolving through GitHub API
    for repo in ANDROID_REPOS:
        apk_name, apk_url = resolve_github_apk(repo)
        if apk_url:
            print(f"  Found APK: {apk_name}")
            dest = target_dir / apk_name
            if download_with_progress(apk_url, dest):
                # Also create a standard named symlink/copy as PocketPal-AI.apk
                std_dest = target_dir / "PocketPal-AI.apk"
                if not std_dest.exists():
                    try:
                        import shutil
                        shutil.copy2(dest, std_dest)
                    except Exception:
                        pass
                return True

    # 2. Direct fallback URL
    direct_fallbacks = [
        ("PocketPal-AI.apk", "https://github.com/a-ghorbani/pocketpal-ai/releases/download/v1.2.2/app-release.apk"),
        ("ChatterUI.apk", "https://github.com/Vali-98/ChatterUI/releases/latest/download/ChatterUI.apk"),
    ]
    for name, url in direct_fallbacks:
        print(f"  Trying direct link: {url}")
        dest = target_dir / name
        if download_with_progress(url, dest):
            return True

    print("\n  [MANUAL STEP] Could not automatically download APK.")
    print("  Please manually download PocketPal AI on your phone from:")
    print("  👉 Google Play Store: https://play.google.com/store/apps/details?id=com.pocketpalai")
    print("  👉 Or GitHub: https://github.com/a-ghorbani/pocketpal-ai/releases")
    print("  and save the .apk file inside the 'android/' folder on this pendrive.")
    return False


def interactive_menu():
    print("=" * 65)
    print("   CHANDU AI LAB - MODEL & OFFLINE RUNNER DOWNLOADER")
    print("=" * 65)
    print(" Choose what you would like to download onto your pendrive:\n")
    print("   [1] Mobile Bundle (All Mobile Models + Android APK)")
    print("   [2] Fast Mobile Model Only (Llama-3.2-1B - ~770 MB)")
    print("   [3] Multilingual Mobile Model Only (Qwen2.5-1.5B - ~1.1 GB)")
    print("   [4] Android Offline Runner App Only (PocketPal-AI.apk)")
    print("   [5] Download All Mobile Models (1B, 1.5B, 3B) + Android APK")
    print("   [0] Exit\n")
    print("=" * 65)

    choice = input(" Enter your choice (1-5): ").strip()
    if choice in ("1", "5"):
        download_mobile_models(["llama3.2-1b", "qwen2.5-1.5b", "llama3.2-3b"])
        download_mobile_apk()
    elif choice == "2":
        download_mobile_models(["llama3.2-1b"])
    elif choice == "3":
        download_mobile_models(["qwen2.5-1.5b"])
    elif choice == "4":
        download_mobile_apk()
    else:
        print(" Exiting.")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        interactive_menu()
    else:
        cmd = args[0].lower()
        if cmd in ("--mobile", "mobile", "-m"):
            sub = args[1:] if len(args) > 1 else ["llama3.2-1b", "qwen2.5-1.5b"]
            download_mobile_models(sub)
        elif cmd in ("--apk", "apk"):
            download_mobile_apk()
        elif cmd in ("--all-mobile", "all-mobile"):
            download_mobile_models(["llama3.2-1b", "qwen2.5-1.5b", "llama3.2-3b"])
            download_mobile_apk()
        else:
            download_mobile_models(args)
