"""hw_detect.py - Intelligent hardware detection. Standard library only (no pip dependencies required).
Detects CPU architecture, physical/logical cores, frequency, RAM + pressure, GPU + VRAM (NVIDIA, AMD, Intel, Apple),
and disk space for local AI model execution.
"""
import ctypes
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

def _run(cmd, timeout=5):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip()
    except Exception:
        return ""

def os_name():
    if "com.termux" in os.environ.get("PREFIX", "") or os.path.exists("/system/build.prop"):
        return "android"
    return {"Windows": "windows", "Darwin": "macos"}.get(platform.system(), "linux")

def arch():
    m = platform.machine().lower()
    if m in ("arm64", "aarch64"):
        return "arm64"
    if m in ("x86_64", "amd64"):
        return "x64"
    if m in ("x86", "i386", "i686"):
        return "x86"
    return m or "x64"

def ram_gb(osn):
    """Return (total_gb, available_gb, memory_pressure_pct)."""
    if osn == "windows":
        class MEM(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)
            ]
        m = MEM()
        m.dwLength = ctypes.sizeof(MEM)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        total = m.ullTotalPhys / 2**30
        avail = m.ullAvailPhys / 2**30
        pressure = float(m.dwMemoryLoad)
        return total, avail, pressure

    if osn == "macos":
        total = int(_run(["sysctl", "-n", "hw.memsize"]) or 0) / 2**30
        vm = _run(["vm_stat"])
        mp = re.search(r"page size of (\d+)", vm)
        page = int(mp.group(1)) if mp else 16384
        pages = 0
        for key in ("Pages free", "Pages inactive", "Pages speculative"):
            mm = re.search(key + r":\s+(\d+)", vm)
            pages += int(mm.group(1)) if mm else 0
        avail = (pages * page) / 2**30
        used = max(0.0, total - avail)
        pressure = round((used / total * 100), 1) if total > 0 else 50.0
        return total, avail, pressure

    # Linux and Android
    info = {}
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                parts = line.split(":", 1)
                if len(parts) == 2:
                    k, v = parts
                    info[k.strip()] = int(v.split()[0])  # kB
            total = info.get("MemTotal", 0) / 2**20
            avail = info.get("MemAvailable", info.get("MemFree", 0)) / 2**20
            used = max(0.0, total - avail)
            pressure = round((used / total * 100), 1) if total > 0 else 50.0
            return total, avail, pressure
    except Exception:
        return 8.0, 4.0, 50.0

def cpu_info(osn):
    """Detects CPU model, physical cores, logical threads, AVX2 support, and base clock."""
    threads = os.cpu_count() or 4
    cores = threads // 2 if threads >= 4 else threads
    freq_mhz = 0
    name = platform.processor() or "Unknown CPU"
    avx2 = True

    if osn == "windows":
        try:
            avx2 = bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(40))  # PF_AVX2
        except Exception:
            avx2 = False

        # Query wmic or powershell for physical cores, name, and clock
        wmic_out = _run(["wmic", "cpu", "get", "Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed", "/format:csv"])
        if wmic_out:
            lines = [l.strip() for l in wmic_out.splitlines() if l.strip()]
            if len(lines) >= 2:
                parts = lines[-1].split(",")
                # Format: Node,MaxClockSpeed,Name,NumberOfCores,NumberOfLogicalProcessors
                if len(parts) >= 5:
                    try:
                        freq_mhz = int(parts[1]) if parts[1].isdigit() else 0
                        name = parts[2] or name
                        cores = int(parts[3]) if parts[3].isdigit() else cores
                        threads = int(parts[4]) if parts[4].isdigit() else threads
                    except Exception:
                        pass
    elif osn == "macos":
        name = _run(["sysctl", "-n", "machdep.cpu.brand_string"]) or name
        c = _run(["sysctl", "-n", "hw.physicalcpu"])
        if c.isdigit():
            cores = int(c)
        f = _run(["sysctl", "-n", "hw.cpufrequency"])
        if f.isdigit():
            freq_mhz = int(int(f) / 1_000_000)
        if arch() == "x64":
            avx2 = "AVX2" in _run(["sysctl", "-n", "machdep.cpu.leaf7_features"])
    else:  # Linux & Android
        try:
            txt = open("/proc/cpuinfo").read()
            mn = re.search(r"(model name|Hardware)\s*:\s*(.+)", txt)
            name = mn.group(2).strip() if mn else name
            core_matches = set(re.findall(r"core id\s*:\s*(\d+)", txt))
            if core_matches:
                cores = len(core_matches)
            mhz_match = re.search(r"cpu MHz\s*:\s*([\d\.]+)", txt)
            if mhz_match:
                freq_mhz = int(float(mhz_match.group(1)))
            if arch() == "x64":
                avx2 = " avx2" in txt
        except Exception:
            pass

    return {
        "name": name,
        "cores": cores,
        "threads": threads,
        "freq_mhz": freq_mhz,
        "avx2": avx2
    }

def gpu_info(osn, ar):
    """
    Detects GPU and VRAM (NVIDIA, AMD ROCm, Intel Arc, Apple Silicon Metal).
    Returns dict(vendor, name, vram_gb, backend) or None.
    """
    # 1. Apple Silicon (Unified Memory)
    if osn == "macos" and ar == "arm64":
        total = int(_run(["sysctl", "-n", "hw.memsize"]) or 0) / 2**30
        return {
            "vendor": "apple",
            "name": "Apple Silicon GPU (Unified Metal)",
            "vram_gb": round(total * 0.70, 1),
            "backend": "metal"
        }

    # 2. NVIDIA GPUs (via nvidia-smi)
    if shutil.which("nvidia-smi"):
        out = _run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"])
        if out:
            lines = out.splitlines()
            if lines and "," in lines[0]:
                parts = [x.strip() for x in lines[0].split(",")]
                name = parts[0]
                mem = parts[1] if len(parts) > 1 and parts[1].isdigit() else "0"
                return {
                    "vendor": "nvidia",
                    "name": name,
                    "vram_gb": round(int(mem) / 1024, 1),
                    "backend": "cuda"
                }

    # 3. AMD ROCm / Radeon GPUs
    if shutil.which("rocm-smi"):
        out = _run(["rocm-smi", "--showmeminfo", "vram", "--csv"])
        if out:
            m = re.search(r"(\d+)\s*MB", out, re.IGNORECASE)
            vram_mb = int(m.group(1)) if m else 4096
            return {
                "vendor": "amd",
                "name": "AMD Radeon GPU (ROCm)",
                "vram_gb": round(vram_mb / 1024, 1),
                "backend": "rocm"
            }

    # 4. Intel Arc / Xe GPUs
    if shutil.which("xpu-smi"):
        out = _run(["xpu-smi", "discovery"])
        if out:
            return {
                "vendor": "intel",
                "name": "Intel Arc / Xe GPU",
                "vram_gb": 8.0,
                "backend": "sycl"
            }

    # 5. Windows WMI secondary GPU check (AMD / Intel dedicated)
    if osn == "windows":
        wmic_gpu = _run(["wmic", "path", "win32_VideoController", "get", "Name,AdapterRAM", "/format:csv"])
        if wmic_gpu:
            lines = [l.strip() for l in wmic_gpu.splitlines() if l.strip()]
            for line in lines[1:]:
                parts = line.split(",")
                if len(parts) >= 3:
                    adapter_ram = parts[1].strip()
                    g_name = parts[2].strip()
                    if adapter_ram.isdigit() and int(adapter_ram) > 1024 * 1024 * 1024:
                        ram_gb_val = round(int(adapter_ram) / 2**30, 1)
                        vendor = "amd" if "radeon" in g_name.lower() or "amd" in g_name.lower() else "intel" if "intel" in g_name.lower() or "arc" in g_name.lower() else "generic"
                        return {
                            "vendor": vendor,
                            "name": g_name,
                            "vram_gb": ram_gb_val,
                            "backend": "vulkan"
                        }

    return None

def disk_info(path=None):
    """Returns total, used, and available disk space in GB for model/RAG storage."""
    target_path = Path(path or ".").resolve()
    try:
        usage = shutil.disk_usage(target_path)
        return {
            "total_gb": round(usage.total / 2**30, 1),
            "free_gb": round(usage.free / 2**30, 1),
            "used_gb": round(usage.used / 2**30, 1),
            "path": str(target_path)
        }
    except Exception:
        return {"total_gb": 64.0, "free_gb": 32.0, "used_gb": 32.0, "path": str(target_path)}

def detect(root_path=None):
    osn = os_name()
    ar = arch()
    total_ram, avail_ram, pressure = ram_gb(osn)
    cpu = cpu_info(osn)
    gpu = gpu_info(osn, ar)
    disk = disk_info(root_path)

    return {
        "os": osn,
        "arch": ar,
        "ram_total_gb": round(total_ram, 1),
        "ram_available_gb": round(avail_ram, 1),
        "memory_pressure_pct": round(pressure, 1),
        "cpu_name": cpu["name"],
        "cpu_cores": cpu["cores"],
        "cpu_threads": cpu["threads"],
        "cpu_freq_mhz": cpu["freq_mhz"],
        "avx2": cpu["avx2"],
        "gpu": gpu,
        "disk": disk
    }

if __name__ == "__main__":
    import json
    print(json.dumps(detect(), indent=2))
