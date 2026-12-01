"""Unit tests for the unified 100% offline context router and model filtering."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

import context_router
import llm


def test_intent_detection():
    assert context_router.detect_intent("hi")["is_greeting"] is True
    assert context_router.detect_intent("today gold price")["is_realtime"] is True
    assert context_router.detect_intent("write a working calculator code in index.html")["effective_task"] == "coding"
    assert context_router.detect_intent("find nearest hospital to me")["is_facility"] is True
    assert context_router.detect_intent("how to apply a tourniquet for severe bleeding")["is_survival"] is True
    tr = context_router.detect_intent("can u translate big elephant in tamil")
    assert tr["detected_lang"] == "Tamil"


def test_survival_vault_context_injected():
    res = context_router.build_offline_context(ROOT, "How do I purify cloudy water with bleach?", task="chat")
    assert res["intent"]["is_survival"] is True
    assert any("Bleach" in b or "bleach" in b for b in res["context_blocks"])
    assert len(res["sources"]) > 0


def test_offline_facilities_context_injected_without_map():
    res = context_router.build_offline_context(ROOT, "find nearest hospital in Chennai", task="chat")
    assert res["intent"]["is_facility"] is True
    joined = "\n".join(res["context_blocks"])
    assert "Apollo Hospitals" in joined or "Government General Hospital" in joined

    res_plural = context_router.build_offline_context(
        ROOT,
        "Find nearby hospitals, clinics, pharmacies, shelters around 13.13377, 80.19150.",
        task="chat",
    )
    assert res_plural["intent"]["is_facility"] is True
    joined_p = "\n".join(res_plural["context_blocks"])
    assert "km away" in joined_p


def test_realtime_guardrail_injected():
    res = context_router.build_offline_context(ROOT, "today gold price", task="chat")
    assert res["intent"]["is_realtime"] is True
    assert "100% OFFLINE" in res["extra_system_context"]


def test_no_think_not_polluting_prompts():
    for key, text in llm.PROMPTS.items():
        assert "/no_think" not in text, f"/no_think should not be hardcoded in PROMPTS[{key}]"
