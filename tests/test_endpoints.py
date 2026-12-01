"""
Integration tests for Chandu AI Lab core endpoints and features.
"""
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from main import app

@pytest.fixture
def client():
    return TestClient(app)

def test_ui_home(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "micBtn" in r.text
    assert "securityModal" in r.text
    assert "compareDocsModal" in r.text
    assert "researchHub" in r.text

def test_survival_handbook_download(client):
    r = client.get("/api/survival/handbook")
    assert r.status_code == 200
    assert len(r.content) > 100

def test_map_facilities_search(client):
    r = client.get("/api/map/facilities?category=nearest+hospital")
    assert r.status_code == 200
    assert r.json()["count"] > 0

def test_voice_speak_and_playback(client):
    r = client.post("/api/voice/speak", json={"text": "Emergency warning test", "language": "en"})
    assert r.status_code == 200
    url = r.json().get("audio_url")
    assert url is not None
    r_audio = client.get(url)
    assert r_audio.status_code == 200
    assert len(r_audio.content) > 500

def test_conversation_memory_lifecycle(client):
    r_save = client.post("/api/memory/conversations", json={
        "title": "Tactical Evacuation Plan",
        "messages": [
            {"role": "user", "content": "What is the best route?"},
            {"role": "assistant", "content": "Head north toward designated shelter."}
        ]
    })
    assert r_save.status_code == 200
    cid = r_save.json()["conversation"]["id"]
    
    r_list = client.get("/api/memory/conversations")
    assert any(c["id"] == cid for c in r_list.json()["conversations"])
    
    r_get = client.get(f"/api/memory/conversations/{cid}")
    assert r_get.status_code == 200
    assert r_get.json()["title"] == "Tactical Evacuation Plan"
    
    r_del = client.delete(f"/api/memory/conversations/{cid}")
    assert r_del.status_code == 200

def test_security_status_and_audit(client):
    r_status = client.get("/api/security/status")
    assert r_status.status_code == 200
    assert r_status.json()["local_only_mode"] is True

    r_audit = client.get("/api/security/audit")
    assert r_audit.status_code == 200
    assert "logs" in r_audit.json()

def test_research_offline_search(client):
    r = client.get("/api/research/search/offline?q=water")
    assert r.status_code == 200
    assert "results" in r.json()
