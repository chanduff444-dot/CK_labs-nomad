"""
hw_detect.py - Lightweight hardware detector shim forwarding to app.hw_detect.
"""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
_app_hw_path = HERE / "app" / "hw_detect.py"

_spec = importlib.util.spec_from_file_location("app_hw_detect_module", _app_hw_path)
_app_hw_detect = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_app_hw_detect)

def detect(root_path=None):
    return _app_hw_detect.detect(root_path or HERE)
