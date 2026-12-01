"""
Unit tests for newly implemented Chandu AI Lab features:
- Intelligent Hardware Detection
- Document Intelligence & BM25 Hybrid Search
- Local Memory Management & Encryption
- Security & Privacy Audit Engine
"""
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

import hw_detect
import memory
import rag
import security

def test_hardware_detection_fields():
    hw = hw_detect.detect(ROOT)
    assert "os" in hw
    assert "arch" in hw
    assert "ram_total_gb" in hw
    assert "ram_available_gb" in hw
    assert "memory_pressure_pct" in hw
    assert "cpu_name" in hw
    assert "cpu_cores" in hw
    assert "cpu_threads" in hw
    assert "disk" in hw
    assert hw["disk"]["free_gb"] > 0

def test_memory_engine_crud_and_search():
    # 1. Save conversation
    msgs = [
        {"role": "user", "content": "How do I filter water in an emergency?"},
        {"role": "assistant", "content": "Boil for 1 minute or use a sand charcoal filter."}
    ]
    session = memory.save_conversation(msgs, title="Water Purification Test")
    assert session["id"] is not None
    assert session["title"] == "Water Purification Test"
    
    # 2. Add fact
    fact = memory.add_fact("User is located in an off-grid zone", tags=["profile", "tactical"])
    assert fact["id"] is not None

    # 3. Save project
    proj = memory.save_project("Emergency Preparedness", notes=["Solar panels ready", "Ham radio tested"])
    assert proj["name"] == "Emergency Preparedness"

    # 4. Search
    res = memory.search_all("water purification")
    assert len(res["conversations"]) > 0

    # 5. Encryption roundtrip
    plain = "Confidential Survival Coordinates: 13.0827, 80.2707"
    enc = memory.encrypt(plain, "my_secret_pass")
    dec = memory.decrypt(enc, "my_secret_pass")
    assert dec == plain

    # Cleanup test data
    memory.delete_conversation(session["id"])
    memory.delete_fact(fact["id"])

def test_rag_bm25_and_highlight():
    # Test BM25
    corpus = [
        "Tourniquets are used for severe arterial limb bleeding.",
        "Solar battery charging requires sunlight and PWM or MPPT charge controllers.",
        "Drinking water must be purified by boiling or chemical treatment."
    ]
    bm25 = rag._BM25(corpus)
    scores = bm25.score("tourniquet bleeding")
    assert scores[0] > scores[1]
    assert scores[0] > scores[2]

    # Test highlight
    highlighted = rag._highlight("Apply tourniquet to stop bleeding", "tourniquet")
    assert "**tourniquet**" in highlighted

def test_security_audit_and_lock():
    security.log_audit("TEST_ACTION", "Testing unit audit log")
    logs = security.get_audit_logs(limit=10)
    assert len(logs) > 0
    assert any(l["action"] == "TEST_ACTION" for l in logs)

    # Test PIN lock
    assert security.set_lock_pin("9876") is True
    assert security.verify_lock_pin("9876") is True
    assert security.verify_lock_pin("0000") is False
    assert security.remove_lock_pin("9876") is True
