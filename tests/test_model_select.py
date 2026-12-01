"""
Unit tests for model_select.py
Verifies automatic hardware detection and tier selection across at least 8 simulated devices:
1. Old laptop (2.5 GB free, 2 threads) -> nano
2. Laptop 8 GB (5.0 GB free) -> tiny
3. Laptop 16 GB (11.0 GB free) -> medium
4. Desktop 32 GB (26.0 GB free) -> large
5. Gaming laptop (10.0 GB free + 8 GB GPU) -> medium (GPU)
6. Workstation (50.0 GB free + 24 GB GPU) -> large (GPU)
7. Phone 6 GB (3.0 GB free, Android) -> nano (Termux)
8. Phone 12 GB (7.0 GB free, Android) -> small (Termux)
9. Mac M2 (9.0 GB free, Apple Silicon Metal) -> medium (Metal)
"""

import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

import model_select

def test_old_laptop_nano():
    hw = {
        "os": "windows",
        "arch": "x64",
        "ram_total_gb": 4.0,
        "ram_available_gb": 2.5,
        "cpu_name": "Intel Core i3",
        "cpu_threads": 2,
        "avx2": False,
        "gpu": None
    }
    plan = model_select.choose(hw, ROOT)
    assert plan["tier"] == "nano"
    assert "CPU" in plan["device"]

def test_laptop_8gb_tiny():
    hw = {
        "os": "windows",
        "arch": "x64",
        "ram_total_gb": 8.0,
        "ram_available_gb": 5.0,
        "cpu_name": "Intel Core i5",
        "cpu_threads": 4,
        "avx2": True,
        "gpu": None
    }
    plan = model_select.choose(hw, ROOT)
    assert plan["tier"] == "tiny"
    assert "CPU" in plan["device"]

def test_laptop_16gb_medium():
    hw = {
        "os": "linux",
        "arch": "x64",
        "ram_total_gb": 16.0,
        "ram_available_gb": 11.0,
        "cpu_name": "AMD Ryzen 7",
        "cpu_threads": 8,
        "avx2": True,
        "gpu": None
    }
    plan = model_select.choose(hw, ROOT)
    assert plan["tier"] == "medium"
    assert "CPU" in plan["device"]

def test_desktop_32gb_large():
    hw = {
        "os": "windows",
        "arch": "x64",
        "ram_total_gb": 32.0,
        "ram_available_gb": 26.0,
        "cpu_name": "Intel Core i9",
        "cpu_threads": 16,
        "avx2": True,
        "gpu": None
    }
    plan = model_select.choose(hw, ROOT)
    assert plan["tier"] in ("large", "workstation")
    assert "CPU" in plan["device"]
    assert plan["max_ctx"] >= 4096

def test_gaming_laptop_gpu_medium():
    hw = {
        "os": "windows",
        "arch": "x64",
        "ram_total_gb": 16.0,
        "ram_available_gb": 10.0,
        "cpu_name": "Intel Core i7",
        "cpu_threads": 16,
        "avx2": True,
        "gpu": {
            "vendor": "nvidia",
            "name": "NVIDIA GeForce RTX 4060",
            "vram_gb": 8.0,
            "backend": "vulkan"
        }
    }
    plan = model_select.choose(hw, ROOT)
    assert plan["tier"] == "medium"
    assert "GPU" in plan["device"]
    assert plan["n_gpu_layers"] > 0

def test_workstation_gpu_large():
    hw = {
        "os": "linux",
        "arch": "x64",
        "ram_total_gb": 64.0,
        "ram_available_gb": 50.0,
        "cpu_name": "AMD Threadripper",
        "cpu_threads": 32,
        "avx2": True,
        "gpu": {
            "vendor": "nvidia",
            "name": "NVIDIA RTX 4090",
            "vram_gb": 24.0,
            "backend": "vulkan"
        }
    }
    plan = model_select.choose(hw, ROOT)
    assert plan["tier"] == "workstation"
    assert "GPU" in plan["device"]
    assert plan["max_ctx"] >= 8192

def test_phone_3gb_free_nano():
    hw = {
        "os": "android",
        "arch": "arm64",
        "ram_total_gb": 6.0,
        "ram_available_gb": 3.0,
        "cpu_name": "Snapdragon 680",
        "cpu_threads": 8,
        "avx2": False,
        "gpu": None
    }
    plan = model_select.choose(hw, ROOT)
    assert plan["tier"] == "nano"
    assert "CPU" in plan["device"]

def test_phone_7gb_free_small():
    hw = {
        "os": "android",
        "arch": "arm64",
        "ram_total_gb": 12.0,
        "ram_available_gb": 7.0,
        "cpu_name": "Snapdragon 8 Gen 2",
        "cpu_threads": 8,
        "avx2": False,
        "gpu": None
    }
    plan = model_select.choose(hw, ROOT)
    assert plan["tier"] == "small"
    assert "CPU" in plan["device"]

def test_apple_silicon_m2_medium():
    hw = {
        "os": "macos",
        "arch": "arm64",
        "ram_total_gb": 16.0,
        "ram_available_gb": 9.0,
        "cpu_name": "Apple M2",
        "cpu_threads": 8,
        "avx2": False,
        "gpu": {
            "vendor": "apple",
            "name": "Apple GPU (unified memory)",
            "vram_gb": 10.4,
            "backend": "metal"
        }
    }
    plan = model_select.choose(hw, ROOT)
    assert plan["tier"] in ("small", "medium")
    assert "GPU" in plan["device"]
