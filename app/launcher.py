"""launcher.py - portable entry point for every device.
Detects hardware → picks model tier → starts Ollama from pendrive → opens UI.
"""
import argparse, atexit, importlib.util, json, os, shutil, socket
import subprocess, sys, time, urllib.request, webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("PORTABLE_ROOT", str(HERE.parent)))

sys.path.insert(0, str(HERE))

from hw_detect import detect        # noqa: E402  (works without psutil via fallback)
from model_select import choose     # noqa: E402

procs = []

def stop_all():
    for p in procs:
        try:
            if p.poll() is None:
                p.terminate()
        except Exception:
            pass

atexit.register(stop_all)


# ------------------------------------------------------------------
# Utility helpers
# ------------------------------------------------------------------
def free_port(start=8501):
    for port in range(start, start + 60):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise SystemExit("No free local port found in range.")


def ping(url, timeout=1.5):
    try:
        r = urllib.request.urlopen(
            urllib.request.Request(url, headers={"User-Agent": "ChanduAI"}),
            timeout=timeout,
        )
        return r.status in (200, 404)
    except Exception:
        return False


def wait_ready(url, proc, timeout=120):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if proc and proc.poll() is not None:
            raise SystemExit("Server stopped unexpectedly.")
        if ping(url):
            return
        time.sleep(1)
    print(f"  [WARN] {url} did not respond within {timeout}s - continuing anyway.")


def find_ollama():
    """Return path to Ollama: pendrive-local first, then system PATH."""
    # 1. Pendrive binary
    for name in ("ollama.exe", "ollama"):
        local = ROOT / "runtime" / "ollama" / name
        if local.exists():
            return str(local)
    # 2. /tmp copy (needed for noexec drives on Linux/macOS)
    tmp = Path("/tmp/chandurai_ollama")
    if tmp.exists() and tmp.stat().st_size > 1_000_000:
        return str(tmp)
    # 3. System PATH
    found = shutil.which("ollama.exe") or shutil.which("ollama")
    return found


def ollama_running():
    return ping("http://127.0.0.1:11434/api/tags", timeout=1)


def start_ollama(exe, env):
    """Start Ollama and return the process, or None if already running."""
    if ollama_running():
        print("  Ollama already running on port 11434.")
        return None

    if not exe:
        print("  [WARN] Ollama not found - responses will not work.")
        return None

    # On noexec drives (exFAT USB on Linux/macOS), copy to /tmp
    if os.name != "nt" and not os.access(exe, os.X_OK):
        tmp = "/tmp/chandurai_ollama"
        shutil.copy2(exe, tmp)
        os.chmod(tmp, 0o755)
        exe = tmp

    print(f"  Starting Ollama from pendrive: {exe}")
    proc = subprocess.Popen(
        [exe, "serve"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    procs.append(proc)

    # Wait up to 20s for Ollama to be ready
    for _ in range(20):
        time.sleep(1)
        if ollama_running():
            print("  Ollama engine ready on port 11434.")
            return proc
        if proc.poll() is not None:
            print("  [WARN] Ollama exited early.")
            return proc

    print("  [WARN] Ollama not responding yet - continuing anyway.")
    return proc


def scan_pulled_models():
    """Read which models are actually pulled (stored on pendrive)."""
    models_dir = ROOT / "models" / "ollama" / "models" / "manifests" / "registry.ollama.ai"
    pulled = []
    if models_dir.exists():
        for lib_dir in models_dir.iterdir():
            if lib_dir.is_dir():
                for model_dir in lib_dir.iterdir():
                    if model_dir.is_dir():
                        for tag in model_dir.iterdir():
                            if tag.is_file() and not tag.name.startswith("."):
                                namespace = lib_dir.name
                                mname = model_dir.name
                                tag_name = tag.name
                                if namespace == "library":
                                    pulled.append(f"{mname}:{tag_name}")
                                else:
                                    pulled.append(f"{namespace}/{mname}:{tag_name}")
    return pulled


def get_installed_models(cfg):
    """Return list of installed models: pulled models override config list."""
    pulled = scan_pulled_models()
    if pulled:
        return pulled
    return cfg.get("installed_offline_models", ["gemma3:4b", "mistral:latest"])


# ------------------------------------------------------------------
# Main
# ------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Chandu AI Lab - Portable Offline Assistant")
    ap.add_argument("--tier",       choices=["nano", "tiny", "small", "medium", "large"],
                    help="Force a specific model tier")
    ap.add_argument("--no-browser", action="store_true", help="Don't auto-open browser")
    ap.add_argument("--lan",        action="store_true", help="Expose UI on local network")
    ap.add_argument("--port",       type=int, default=8501, help="UI port (default 8501)")
    args = ap.parse_args()

    print("=" * 60)
    print("   CHANDU AI LAB - Portable Offline AI Assistant")
    print("=" * 60)

    # ---- Hardware detect ----
    try:
        hw = detect(ROOT)
    except Exception as e:
        print(f"  [WARN] hw_detect failed ({e}), using defaults.")
        hw = {
            "os": "windows" if os.name == "nt" else "linux",
            "arch": "x86_64", "ram_total_gb": 8, "ram_available_gb": 6,
            "cpu_name": "Unknown", "cpu_cores": 4, "cpu_threads": 4, "avx2": True, "gpu": None,
        }

    # ---- Choose model tier ----
    try:
        plan = choose(hw, ROOT, args.tier)
    except Exception as e:
        print(f"  [WARN] model_select failed ({e}), using gemma3:4b fallback.")
        plan = {
            "tier": "small", "model": "", "model_file": "none",
            "ollama_model": "gemma3:4b", "ctx": 4096, "max_ctx": 4096,
            "n_gpu_layers": 0, "threads": 4, "runtime": None,
            "reason": "fallback", "device": "CPU", "disk_ok": True
        }

    gpu_str = (hw["gpu"]["name"] + f" ({hw['gpu']['vram_gb']} GB VRAM)") if hw.get("gpu") else "CPU Mode"
    disk_info_str = f"{hw.get('disk', {}).get('free_gb', '?')} GB free" if hw.get("disk") else "unknown"
    pressure_str = f"{hw.get('memory_pressure_pct', '?')}%"
    print(f"  OS   : {hw['os']} ({hw['arch']})")
    print(f"  RAM  : {hw.get('ram_available_gb','?')} GB free / {hw.get('ram_total_gb','?')} GB total (Pressure: {pressure_str})")
    print(f"  CPU  : {hw.get('cpu_name','?')} [{hw.get('cpu_cores','?')} physical cores / {hw.get('cpu_threads','?')} threads, AVX2: {hw.get('avx2', True)}]")
    print(f"  GPU  : {gpu_str}")
    print(f"  Disk : {disk_info_str}")
    print(f"  Tier : {plan['tier'].upper()} -> {plan['ollama_model']} on {plan['device']}")
    print(f"  Ctx  : Default {plan.get('ctx', 4096)} tokens | Dynamic max: {plan.get('max_ctx', 4096)} tokens")
    print(f"  Plan : {plan.get('reason', '')}")
    print()

    # ---- Load config ----
    cfg_path = ROOT / "config" / "models.json"
    cfg = {}
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    installed = get_installed_models(cfg)
    # Best model from tier plan that's actually installed
    preferred = plan["ollama_model"]
    if preferred not in installed and installed:
        preferred = installed[0]

    # ---- Build environment ----
    env = dict(os.environ)
    env.update({
        "HF_HUB_OFFLINE":        "1",
        "TRANSFORMERS_OFFLINE":  "1",
        "TOKENIZERS_PARALLELISM":"false",
        "PYTHONDONTWRITEBYTECODE":"1",
        "PORTABLE_ROOT":         str(ROOT),
        "OLLAMA_MODELS":         str(ROOT / "models" / "ollama"),
        "OLLAMA_ORIGINS":        "*",
        "ACTIVE_MODEL":          preferred,
        "LLM_URL":               "http://127.0.0.1:11434",
    })

    # ---- Save last_run.json (UI reads this for /hardware endpoint) ----
    data_dir = ROOT / "data"
    data_dir.mkdir(exist_ok=True)
    run_info = {
        "hw":   hw,
        "plan": plan,
        "installed_models": installed,
        "preferred_model":  preferred,
    }
    try:
        (data_dir / "last_run.json").write_text(json.dumps(run_info, indent=2), encoding="utf-8")
        # Update config with live installed list
        if installed:
            cfg["installed_offline_models"] = installed
            cfg_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass

    # ---- Start Ollama from pendrive ----
    ollama_exe = find_ollama()
    start_ollama(ollama_exe, env)

    # ---- Start FastAPI backend ----
    if importlib.util.find_spec("uvicorn") is None:
        print("  [ERROR] uvicorn not found. Run SETUP_ONCE.bat to install Python packages.")
        print(f"\n  You can still open Ollama directly at http://127.0.0.1:11434")
        input("  Press Enter to exit ...")
        return

    ui_port = free_port(args.port)
    host    = "0.0.0.0" if args.lan else "127.0.0.1"

    print(f"  Starting FastAPI UI server on port {ui_port} ...")
    ui_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app",
         "--app-dir", str(HERE),
         "--host",   host,
         "--port",   str(ui_port),
         "--log-level", "warning"],
        env=env,
        cwd=str(HERE),
    )
    procs.append(ui_proc)
    wait_ready(f"http://127.0.0.1:{ui_port}/health", ui_proc, timeout=60)

    ui_url = f"http://127.0.0.1:{ui_port}"
    print(f"\n  [READY] -> {ui_url}")

    if args.lan:
        try:
            ip = socket.gethostbyname(socket.gethostname())
            print(f"  [LAN]   -> http://{ip}:{ui_port}  (share with phones/tablets on same Wi-Fi)")
        except Exception:
            pass

    if not args.no_browser:
        try:
            webbrowser.open(ui_url)
        except Exception:
            pass

    print("\n  Running. Press Ctrl+C or close this window to stop.\n")

    try:
        while True:
            time.sleep(1)
            # Restart UI if it crashes
            if ui_proc.poll() is not None:
                print("  [WARN] Backend stopped unexpectedly. Exiting.")
                break
    except KeyboardInterrupt:
        print("\n  Stopping ...")


if __name__ == "__main__":
    main()
