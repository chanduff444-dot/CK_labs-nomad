"""model_select.py - pick the biggest model that safely fits THIS device.

Upgraded with multi-factor selection:
  - 6 tiers: nano / tiny / small / medium / large / workstation
  - Dynamic context-length calculation per model
  - VRAM-first GPU selection (GPU speed > CPU even if CPU fits bigger)
  - Disk space check (warn if model can't be stored)
  - Memory pressure awareness (auto-downgrade when >85%)
  - Better quantization awareness (Q5_K_M, Q8_0 entries)
  - Detailed reason string explaining the selection
"""
import json
import math
import shutil
from pathlib import Path

TIERS = ["nano", "tiny", "small", "medium", "large", "workstation"]
HEADROOM_GB = {"windows": 2.0, "linux": 1.5, "macos": 2.0, "android": 2.0}
MEMORY_PRESSURE_THRESHOLD = 85  # percent — auto-downgrade above this

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def kv_gb(ctx):
    """Rough KV-cache + compute buffer estimate (GB)."""
    return 0.25 + 0.35 * ctx / 4096


def need_gb(m):
    """Minimum RAM/VRAM needed to run model *m* at its default context."""
    return m["size_gb"] * 1.1 + kv_gb(m["ctx"])


def compute_max_ctx(budget_gb, model_size_gb, model_min_ctx, model_max_ctx):
    """Dynamic context length: biggest context that fits *budget_gb*.

    Formula: max_ctx = floor((budget - model_size * 1.1) / 0.35 * 4096)
    Clamped to [min_ctx, max_ctx].
    """
    remaining = budget_gb - model_size_gb * 1.1
    if remaining <= 0:
        return model_min_ctx
    raw = math.floor(remaining / 0.35 * 4096)
    return max(model_min_ctx, min(raw, model_max_ctx))


def check_disk(root, model_file, model_size_gb):
    """Return True if disk has enough room for *model_file*."""
    models_dir = Path(root) / "models"
    model_path = models_dir / model_file
    if model_path.exists():
        return True  # already downloaded
    try:
        usage = shutil.disk_usage(str(models_dir if models_dir.exists() else Path(root)))
        free_gb = usage.free / (1 << 30)
        return free_gb >= model_size_gb
    except OSError:
        return True  # can't check → assume ok


def runtime_folder(hw, use_gpu):
    if hw["os"] == "windows":
        return "win-vulkan" if use_gpu else "win-cpu"
    if hw["os"] == "linux":
        return "linux-vulkan" if use_gpu else "linux-cpu"
    if hw["os"] == "macos":
        return "macos-" + hw["arch"]
    return None  # android: llama-server comes from Termux (pkg)


def _tier_index(tier):
    return TIERS.index(tier)


def _get_memory_pressure(hw):
    """Extract memory pressure percentage from hw dict (0-100)."""
    return hw.get("memory_pressure_pct", hw.get("memory_pressure", 0))


# ---------------------------------------------------------------------------
# main entry point
# ---------------------------------------------------------------------------

def choose(hw, root, force_tier=None):
    cfg_path = Path(root) / "config" / "models.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    # Check existing models, or fall back to catalogue
    existing_models = [m for m in cfg["models"]
                       if (Path(root) / "models" / m["file"]).exists()]
    models = existing_models if existing_models else cfg["models"]
    models.sort(key=lambda m: m["size_gb"])

    # --- selection factors ---------------------------------------------------
    factors = {}

    # CPU capability cap (weak CPUs → limit to 'small')
    cpu_cap = len(TIERS) - 1
    if hw["cpu_threads"] < 4 or not hw.get("avx2", True) or hw["os"] == "android":
        cpu_cap = TIERS.index("small")
        factors["cpu_cap"] = "small (threads<4 or no AVX2 or Android)"
    else:
        factors["cpu_cap"] = TIERS[cpu_cap]

    # Memory pressure — auto-downgrade one tier
    mem_pressure = _get_memory_pressure(hw)
    pressure_downgrade = False
    if mem_pressure > MEMORY_PRESSURE_THRESHOLD:
        cpu_cap = max(0, cpu_cap - 1)
        pressure_downgrade = True
        factors["memory_pressure"] = f"{mem_pressure}% — downgraded cap to {TIERS[cpu_cap]}"
    else:
        factors["memory_pressure"] = f"{mem_pressure}% — ok"

    # Budgets
    headroom = HEADROOM_GB.get(hw["os"], 2.0)
    ram_budget = hw["ram_available_gb"] - headroom
    factors["ram_budget_gb"] = round(ram_budget, 2)

    gpu = hw.get("gpu")
    gpu_budget = (gpu["vram_gb"] - 1.0) if gpu and "vram_gb" in gpu else -1
    if gpu_budget > 0:
        factors["vram_budget_gb"] = round(gpu_budget, 2)
    else:
        factors["gpu"] = "none / insufficient"

    # --- selection helpers ---------------------------------------------------

    def fits(m, budget, cap):
        return need_gb(m) <= budget and _tier_index(m["tier"]) <= cap

    def best(budget, cap):
        fit = [m for m in models if fits(m, budget, cap)]
        return fit[-1] if fit else None

    # --- CPU pick ------------------------------------------------------------
    cpu_pick = best(ram_budget, cpu_cap)

    # --- GPU pick (uncapped by CPU weakness — GPU doesn't care) --------------
    gpu_cap = len(TIERS) - 1
    if pressure_downgrade:
        gpu_cap = max(0, gpu_cap - 1)
    gpu_pick = best(gpu_budget, gpu_cap) if gpu_budget > 0 else None

    # --- VRAM-first: prefer GPU if the model fits in VRAM entirely -----------
    # GPU is faster, so even a *smaller* model on GPU beats bigger on CPU.
    if gpu_pick:
        use_gpu = True
        pick = gpu_pick
        gpu_headroom = gpu_budget - need_gb(gpu_pick)
        why = (f"{pick['file'].split('.')[0].replace('-', ' ')} on GPU "
               f"({gpu['vram_gb']:.0f}GB VRAM, "
               f"{pick['ctx']} default ctx) — "
               f"fits with {gpu_headroom:.1f}GB headroom")
        factors["selection"] = "VRAM-first: model fits on GPU"
    elif cpu_pick:
        use_gpu = False
        pick = cpu_pick
        cpu_headroom = ram_budget - need_gb(cpu_pick)
        why = (f"{pick['file'].split('.')[0].replace('-', ' ')} on CPU "
               f"({hw['ram_available_gb']:.0f}GB RAM avail, "
               f"{pick['ctx']} default ctx) — "
               f"fits with {cpu_headroom:.1f}GB headroom")
        factors["selection"] = "CPU: best fit in RAM"
    else:
        pick = None
        use_gpu = False
        why = ""
        factors["selection"] = "fallback"

    # --- force tier ----------------------------------------------------------
    if force_tier:
        match = [m for m in models if m["tier"] == force_tier]
        if match:
            pick = match[0]
            use_gpu = (gpu_budget > 0 and need_gb(pick) <= gpu_budget)
            why = "forced tier: " + force_tier
            factors["selection"] = "forced tier override"

    # --- absolute fallback ---------------------------------------------------
    if pick is None:
        pick = models[0]
        why = "WARNING: device is below the recommended minimum"
        factors["selection"] = "fallback: device too small"

    # --- dynamic context length ----------------------------------------------
    active_budget = gpu_budget if use_gpu else ram_budget
    min_ctx = pick.get("min_ctx", 512)
    max_ctx_cap = pick.get("max_ctx", 32768)
    computed_ctx = compute_max_ctx(active_budget, pick["size_gb"],
                                  min_ctx, max_ctx_cap)
    factors["computed_max_ctx"] = computed_ctx

    # --- disk space check ----------------------------------------------------
    disk_ok = check_disk(root, pick["file"], pick["size_gb"])
    if not disk_ok:
        why += " | DISK WARNING: not enough free space to store model"
        factors["disk"] = "insufficient"
    else:
        factors["disk"] = "ok"

    # --- threads -------------------------------------------------------------
    t = hw["cpu_threads"]
    threads = max(2, t // 2) if t >= 8 else max(2, t - 1)

    # --- ollama model --------------------------------------------------------
    ollama_model = pick.get("ollama", "gemma3:4b")

    return {
        "tier": pick["tier"],
        "model": str(Path(root) / "models" / pick["file"]),
        "model_file": pick["file"],
        "ollama_model": ollama_model,
        "ctx": pick["ctx"],
        "max_ctx": computed_ctx,
        "n_gpu_layers": 99 if use_gpu else 0,
        "threads": threads,
        "runtime": runtime_folder(hw, use_gpu),
        "reason": why,
        "device": ("GPU: " + gpu["name"]) if (use_gpu and gpu) else "CPU",
        "disk_ok": disk_ok,
        "selection_factors": factors,
    }
