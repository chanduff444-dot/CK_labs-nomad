"""Integration & unit tests for Phases 1-6 Offline Map Intelligence (SQLite + Grounded AI)."""
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from main import app
import context_router


@pytest.fixture
def client():
    return TestClient(app)


def test_tracks_lifecycle_and_gpx_export(client):
    r = client.post("/api/map/tracks", json={
        "name": "Test Patrol Track",
        "points": [
            {"lat": 13.19598, "lon": 80.13310, "alt": 22, "time": "2026-11-27T16:00:00Z"},
            {"lat": 13.19850, "lon": 80.13500, "alt": 24, "time": "2026-11-27T16:05:00Z"},
        ],
        "duration_sec": 300,
        "distance_m": 350,
        "avg_speed_kmh": 4.2,
        "max_speed_kmh": 5.5,
    })
    assert r.status_code == 200
    tid = r.json()["track"]["id"]

    gpx = client.get(f"/api/map/tracks/{tid}/gpx")
    assert gpx.status_code == 200
    assert "<gpx" in gpx.text and "Test Patrol Track" in gpx.text

    assert client.delete(f"/api/map/tracks/{tid}").json()["ok"] is True


def test_waypoints_crud_and_geojson(client):
    r = client.post("/api/map/waypoints", json={
        "name": "Kayar Safe House",
        "category": "shelter",
        "lat": 13.196,
        "lon": 80.133,
        "notes": "Backup solar & water",
    })
    assert r.status_code == 200
    wid = r.json()["waypoint"]["id"]

    gj = client.get("/api/map/waypoints/geojson")
    assert gj.status_code == 200
    assert gj.json()["type"] == "FeatureCollection"
    assert any(f["properties"]["id"] == wid for f in gj.json()["features"])

    assert client.delete(f"/api/map/waypoints/{wid}").json()["ok"] is True


def test_hazards_and_field_notes_and_area_analysis(client):
    rh = client.post("/api/map/hazards", json={
        "name": "Flooded Bridge",
        "hazard_type": "flood",
        "severity": "high",
        "lat": 13.197,
        "lon": 80.134,
        "radius_m": 400,
        "notes": "Water 1m deep",
    })
    assert rh.status_code == 200
    hid = rh.json()["hazard"]["id"]

    rn = client.post("/api/map/notes", json={
        "location_name": "Kayar Junction",
        "lat": 13.1965,
        "lon": 80.1335,
        "observation": "Road construction near junction",
    })
    assert rn.status_code == 200
    nid = rn.json()["note"]["id"]

    ra = client.get("/api/map/analyze?lat=13.196&lon=80.133&radius_km=12")
    assert ra.status_code == 200
    analysis = ra.json()["analysis"]
    assert analysis["offline_coverage"]["total_pois_in_radius"] > 0
    assert any(h["id"] == hid for h in analysis["active_hazards"])
    assert any(n["id"] == nid for n in analysis["nearby_field_notes"])

    # Verify Phase 5 grounded AI context includes hazards, field notes & anti-hallucination rule
    routed = context_router.build_offline_context(
        ROOT,
        "Summarize hazards and my field notes in this area around 13.196, 80.133",
        task="chat",
    )
    joined = "\n".join(routed["context_blocks"])
    assert "Flooded Bridge" in joined
    assert "Road construction near junction" in joined
    assert "I don't have verified information about this location" in routed["extra_system_context"]

    # Cleanup
    assert client.patch(f"/api/map/hazards/{hid}", json={"status": "resolved"}).json()["ok"] is True
    assert client.delete(f"/api/map/hazards/{hid}").json()["ok"] is True
    assert client.delete(f"/api/map/notes/{nid}").json()["ok"] is True


def test_routes_history_and_gpx(client):
    r = client.post("/api/map/routes", json={
        "name": "To Alamathi Hospital",
        "start_lat": 13.19598,
        "start_lon": 80.1331,
        "end_lat": 13.20976,
        "end_lon": 80.11212,
        "distance_km": 2.74,
        "duration_min": 5.0,
        "mode": "driving",
    })
    assert r.status_code == 200
    rid = r.json()["route"]["id"]
    gpx = client.get(f"/api/map/routes/{rid}/gpx")
    assert gpx.status_code == 200 and "<gpx" in gpx.text
    assert client.delete(f"/api/map/routes/{rid}").json()["ok"] is True
