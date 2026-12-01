"""map_store.py - Local SQLite geospatial store for Chandu AI Lab (100% offline).

Stores:
  - GPS tracks (with GPX export)
  - Categorized waypoints (with GeoJSON export)
  - Structured hazard zones (type, severity, radius, status, notes)
  - Personal geographic field notebook entries
  - Route history (with GPX export)
  - Downloaded offline area regions
"""

import json
import math
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape as _xml_escape

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("PORTABLE_ROOT", str(HERE.parent)))
DB_PATH = ROOT / "data" / "map_store.db"
POI_FILE = ROOT / "data" / "map_poi" / "emergency_facilities.json"

_db_lock = threading.Lock()


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _db_lock:
        conn = _connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tracks (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    ended_at TEXT NOT NULL,
                    duration_sec REAL DEFAULT 0,
                    distance_m REAL DEFAULT 0,
                    avg_speed_kmh REAL DEFAULT 0,
                    max_speed_kmh REAL DEFAULT 0,
                    points_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS waypoints (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'custom',
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    notes TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS hazards (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    hazard_type TEXT NOT NULL DEFAULT 'custom',
                    severity TEXT NOT NULL DEFAULT 'moderate',
                    status TEXT NOT NULL DEFAULT 'active',
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    radius_m REAL DEFAULT 300,
                    notes TEXT DEFAULT '',
                    source TEXT DEFAULT 'User report',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS field_notes (
                    id TEXT PRIMARY KEY,
                    location_name TEXT NOT NULL,
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    observation TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS routes (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    start_lat REAL NOT NULL,
                    start_lon REAL NOT NULL,
                    end_lat REAL NOT NULL,
                    end_lon REAL NOT NULL,
                    distance_km REAL DEFAULT 0,
                    duration_min REAL DEFAULT 0,
                    mode TEXT DEFAULT 'driving',
                    geometry_json TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS offline_regions (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    radius_km REAL DEFAULT 15,
                    poi_count INTEGER DEFAULT 0,
                    categories_json TEXT DEFAULT '{}',
                    downloaded_at TEXT NOT NULL
                );
                """
            )
            conn.commit()
        finally:
            conn.close()


init_db()


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )
    return 6371.0 * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


# ── Tracks & GPX ─────────────────────────────────────────────────────
def save_track(
    name: str,
    points: List[Dict[str, Any]],
    duration_sec: float = 0.0,
    distance_m: float = 0.0,
    avg_speed_kmh: float = 0.0,
    max_speed_kmh: float = 0.0,
    started_at: Optional[str] = None,
) -> Dict[str, Any]:
    tid = uuid.uuid4().hex[:10]
    now = _now()
    started = started_at or now
    clean_name = (name or f"Track {now[:10]}").strip()
    with _db_lock:
        conn = _connect()
        try:
            conn.execute(
                """INSERT INTO tracks
                   (id, name, started_at, ended_at, duration_sec, distance_m, avg_speed_kmh, max_speed_kmh, points_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    tid,
                    clean_name,
                    started,
                    now,
                    float(duration_sec),
                    float(distance_m),
                    float(avg_speed_kmh),
                    float(max_speed_kmh),
                    json.dumps(points or []),
                ),
            )
            conn.commit()
        finally:
            conn.close()
    return get_track(tid)


def list_tracks() -> List[Dict[str, Any]]:
    with _db_lock:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT id, name, started_at, ended_at, duration_sec, distance_m, avg_speed_kmh, max_speed_kmh, points_json FROM tracks ORDER BY ended_at DESC"
            ).fetchall()
            out = []
            for r in rows:
                pts = json.loads(r["points_json"] or "[]")
                out.append({
                    "id": r["id"],
                    "name": r["name"],
                    "started_at": r["started_at"],
                    "ended_at": r["ended_at"],
                    "duration_sec": r["duration_sec"],
                    "distance_m": r["distance_m"],
                    "avg_speed_kmh": r["avg_speed_kmh"],
                    "max_speed_kmh": r["max_speed_kmh"],
                    "point_count": len(pts),
                    "points": pts,
                })
            return out
        finally:
            conn.close()


def get_track(tid: str) -> Optional[Dict[str, Any]]:
    with _db_lock:
        conn = _connect()
        try:
            r = conn.execute("SELECT * FROM tracks WHERE id = ?", (tid,)).fetchone()
            if not r:
                return None
            pts = json.loads(r["points_json"] or "[]")
            return {
                "id": r["id"],
                "name": r["name"],
                "started_at": r["started_at"],
                "ended_at": r["ended_at"],
                "duration_sec": r["duration_sec"],
                "distance_m": r["distance_m"],
                "avg_speed_kmh": r["avg_speed_kmh"],
                "max_speed_kmh": r["max_speed_kmh"],
                "point_count": len(pts),
                "points": pts,
            }
        finally:
            conn.close()


def delete_track(tid: str) -> bool:
    with _db_lock:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM tracks WHERE id = ?", (tid,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def track_to_gpx(track: Dict[str, Any]) -> str:
    name = _xml_escape(track.get("name", "Chandu AI Track"))
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<gpx version="1.1" creator="Chandu AI Lab" xmlns="http://www.topografix.com/GPX/1/1">',
        f"  <trk><name>{name}</name><trkseg>",
    ]
    for p in track.get("points", []):
        lat = p.get("lat")
        lon = p.get("lon", p.get("lng"))
        if lat is None or lon is None:
            continue
        ele = f"<ele>{p['alt']}</ele>" if p.get("alt") is not None else ""
        ts = f"<time>{_xml_escape(str(p['time']))}</time>" if p.get("time") else ""
        lines.append(f'    <trkpt lat="{float(lat):.6f}" lon="{float(lon):.6f}">{ele}{ts}</trkpt>')
    lines.append("  </trkseg></trk>")
    lines.append("</gpx>")
    return "\n".join(lines)


# ── Waypoints ────────────────────────────────────────────────────────
def save_waypoint(
    name: str,
    category: str,
    lat: float,
    lon: float,
    notes: str = "",
    wid: Optional[str] = None,
) -> Dict[str, Any]:
    now = _now()
    wid = wid or uuid.uuid4().hex[:10]
    clean_name = (name or "Waypoint").strip()
    clean_cat = (category or "custom").strip().lower()
    with _db_lock:
        conn = _connect()
        try:
            existing = conn.execute("SELECT created_at FROM waypoints WHERE id = ?", (wid,)).fetchone()
            created = existing["created_at"] if existing else now
            conn.execute(
                """INSERT OR REPLACE INTO waypoints
                   (id, name, category, lat, lon, notes, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (wid, clean_name, clean_cat, float(lat), float(lon), (notes or "").strip(), created, now),
            )
            conn.commit()
        finally:
            conn.close()
    return {
        "id": wid, "name": clean_name, "category": clean_cat,
        "lat": float(lat), "lon": float(lon), "notes": (notes or "").strip(),
        "created_at": created, "updated_at": now,
    }


def list_waypoints(category: Optional[str] = None, query: Optional[str] = None) -> List[Dict[str, Any]]:
    with _db_lock:
        conn = _connect()
        try:
            rows = conn.execute("SELECT * FROM waypoints ORDER BY updated_at DESC").fetchall()
            out = [dict(r) for r in rows]
        finally:
            conn.close()
    if category and category.lower() != "all":
        out = [w for w in out if w["category"].lower() == category.lower()]
    if query:
        q = query.lower().strip()
        out = [w for w in out if q in w["name"].lower() or q in w["notes"].lower() or q in w["category"].lower()]
    return out


def delete_waypoint(wid: str) -> bool:
    with _db_lock:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM waypoints WHERE id = ?", (wid,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def waypoints_to_geojson() -> Dict[str, Any]:
    wps = list_waypoints()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [w["lon"], w["lat"]]},
                "properties": {
                    "id": w["id"],
                    "name": w["name"],
                    "category": w["category"],
                    "notes": w["notes"],
                    "created_at": w["created_at"],
                },
            }
            for w in wps
        ],
    }


# ── Hazards ──────────────────────────────────────────────────────────
def save_hazard(
    name: str,
    hazard_type: str,
    severity: str,
    lat: float,
    lon: float,
    radius_m: float = 300.0,
    notes: str = "",
    source: str = "User report",
    status: str = "active",
    hid: Optional[str] = None,
) -> Dict[str, Any]:
    hid = hid or uuid.uuid4().hex[:10]
    now = _now()
    clean_type = (hazard_type or "custom").strip().lower()
    clean_sev = severity.lower() if (severity or "").lower() in ("low", "moderate", "high") else "moderate"
    clean_status = status.lower() if (status or "").lower() in ("active", "resolved") else "active"
    clean_name = (name or f"{clean_type.replace('_', ' ').title()} Zone").strip()
    with _db_lock:
        conn = _connect()
        try:
            conn.execute(
                """INSERT OR REPLACE INTO hazards
                   (id, name, hazard_type, severity, status, lat, lon, radius_m, notes, source, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    hid, clean_name, clean_type, clean_sev, clean_status,
                    float(lat), float(lon), float(radius_m or 300),
                    (notes or "").strip(), (source or "User report").strip(), now,
                ),
            )
            conn.commit()
        finally:
            conn.close()
    return {
        "id": hid, "name": clean_name, "hazard_type": clean_type, "severity": clean_sev,
        "status": clean_status, "lat": float(lat), "lon": float(lon), "radius_m": float(radius_m or 300),
        "notes": (notes or "").strip(), "source": (source or "User report").strip(), "created_at": now,
    }


def list_hazards(status: Optional[str] = None) -> List[Dict[str, Any]]:
    with _db_lock:
        conn = _connect()
        try:
            if status:
                rows = conn.execute("SELECT * FROM hazards WHERE status = ? ORDER BY created_at DESC", (status,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM hazards ORDER BY created_at DESC").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def update_hazard_status(hid: str, status: str) -> bool:
    st = "resolved" if status == "resolved" else "active"
    with _db_lock:
        conn = _connect()
        try:
            cur = conn.execute("UPDATE hazards SET status = ? WHERE id = ?", (st, hid))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def delete_hazard(hid: str) -> bool:
    with _db_lock:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM hazards WHERE id = ?", (hid,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


# ── Field Notebook ───────────────────────────────────────────────────
def add_field_note(location_name: str, lat: float, lon: float, observation: str) -> Dict[str, Any]:
    nid = uuid.uuid4().hex[:10]
    now = _now()
    loc = (location_name or f"{lat:.4f}, {lon:.4f}").strip()
    obs = (observation or "").strip()
    with _db_lock:
        conn = _connect()
        try:
            conn.execute(
                "INSERT INTO field_notes (id, location_name, lat, lon, observation, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (nid, loc, float(lat), float(lon), obs, now),
            )
            conn.commit()
        finally:
            conn.close()
    return {"id": nid, "location_name": loc, "lat": float(lat), "lon": float(lon), "observation": obs, "created_at": now}


def list_field_notes(query: Optional[str] = None) -> List[Dict[str, Any]]:
    with _db_lock:
        conn = _connect()
        try:
            rows = conn.execute("SELECT * FROM field_notes ORDER BY created_at DESC").fetchall()
            out = [dict(r) for r in rows]
        finally:
            conn.close()
    if query:
        q = query.lower().strip()
        out = [n for n in out if q in n["location_name"].lower() or q in n["observation"].lower()]
    return out


def delete_field_note(nid: str) -> bool:
    with _db_lock:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM field_notes WHERE id = ?", (nid,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


# ── Route History ────────────────────────────────────────────────────
def save_route(
    name: str,
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    distance_km: float = 0.0,
    duration_min: float = 0.0,
    mode: str = "driving",
    geometry: Optional[List[List[float]]] = None,
) -> Dict[str, Any]:
    rid = uuid.uuid4().hex[:10]
    now = _now()
    clean_name = (name or "Saved Route").strip()
    geom = geometry or [[start_lat, start_lon], [end_lat, end_lon]]
    with _db_lock:
        conn = _connect()
        try:
            conn.execute(
                """INSERT INTO routes
                   (id, name, start_lat, start_lon, end_lat, end_lon, distance_km, duration_min, mode, geometry_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (rid, clean_name, float(start_lat), float(start_lon), float(end_lat), float(end_lon),
                 float(distance_km), float(duration_min), mode or "driving", json.dumps(geom), now),
            )
            conn.commit()
        finally:
            conn.close()
    return get_route(rid)


def list_routes() -> List[Dict[str, Any]]:
    with _db_lock:
        conn = _connect()
        try:
            rows = conn.execute("SELECT * FROM routes ORDER BY created_at DESC LIMIT 30").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["geometry"] = json.loads(d.pop("geometry_json", "[]") or "[]")
                out.append(d)
            return out
        finally:
            conn.close()


def get_route(rid: str) -> Optional[Dict[str, Any]]:
    with _db_lock:
        conn = _connect()
        try:
            r = conn.execute("SELECT * FROM routes WHERE id = ?", (rid,)).fetchone()
            if not r:
                return None
            d = dict(r)
            d["geometry"] = json.loads(d.pop("geometry_json", "[]") or "[]")
            return d
        finally:
            conn.close()


def delete_route(rid: str) -> bool:
    with _db_lock:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM routes WHERE id = ?", (rid,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def route_to_gpx(route: Dict[str, Any]) -> str:
    pts = [{"lat": p[0], "lon": p[1]} for p in route.get("geometry", []) if len(p) >= 2]
    return track_to_gpx({"name": route.get("name", "Route"), "points": pts})


# ── Offline Regions ──────────────────────────────────────────────────
def record_offline_region(
    name: str,
    lat: float,
    lon: float,
    radius_km: float,
    poi_count: int,
    categories: Dict[str, int],
) -> Dict[str, Any]:
    rid = uuid.uuid4().hex[:10]
    now = _now()
    clean_name = (name or f"Area ({lat:.3f}, {lon:.3f})").strip()
    with _db_lock:
        conn = _connect()
        try:
            conn.execute(
                """INSERT INTO offline_regions
                   (id, name, lat, lon, radius_km, poi_count, categories_json, downloaded_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (rid, clean_name, float(lat), float(lon), float(radius_km), int(poi_count), json.dumps(categories or {}), now),
            )
            conn.commit()
        finally:
            conn.close()
    return {
        "id": rid, "name": clean_name, "lat": float(lat), "lon": float(lon),
        "radius_km": float(radius_km), "poi_count": int(poi_count),
        "categories": categories or {}, "downloaded_at": now,
    }


def list_offline_regions() -> List[Dict[str, Any]]:
    with _db_lock:
        conn = _connect()
        try:
            rows = conn.execute("SELECT * FROM offline_regions ORDER BY downloaded_at DESC").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["categories"] = json.loads(d.pop("categories_json", "{}") or "{}")
                out.append(d)
            return out
        finally:
            conn.close()


def delete_offline_region(rid: str) -> bool:
    with _db_lock:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM offline_regions WHERE id = ?", (rid,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


# ── Emergency Area Analysis (Phase 3 + Phase 5 Grounding) ────────────
def analyze_area(lat: float, lon: float, radius_km: float = 12.0) -> Dict[str, Any]:
    """Return structured, verified offline intelligence around (lat, lon)."""
    facilities = []
    if POI_FILE.exists():
        try:
            facilities = json.loads(POI_FILE.read_text(encoding="utf-8")).get("facilities", [])
        except Exception:
            facilities = []

    nearby_pois: List[Dict[str, Any]] = []
    by_category: Dict[str, int] = {}
    for f in facilities:
        try:
            d = haversine_km(lat, lon, float(f["lat"]), float(f["lon"]))
        except Exception:
            continue
        if d <= radius_km:
            item = dict(f)
            item["distance_km"] = round(d, 2)
            nearby_pois.append(item)
            cat = item.get("category", "other")
            by_category[cat] = by_category.get(cat, 0) + 1
    nearby_pois.sort(key=lambda x: x["distance_km"])

    nearby_waypoints = []
    for w in list_waypoints():
        d = haversine_km(lat, lon, w["lat"], w["lon"])
        if d <= radius_km:
            nearby_waypoints.append(dict(w, distance_km=round(d, 2)))
    nearby_waypoints.sort(key=lambda x: x["distance_km"])

    active_hazards = []
    for h in list_hazards(status="active"):
        d = haversine_km(lat, lon, h["lat"], h["lon"])
        if d <= max(radius_km, 25.0):
            active_hazards.append(dict(h, distance_km=round(d, 2)))
    active_hazards.sort(key=lambda x: x["distance_km"])

    nearby_notes = []
    for n in list_field_notes():
        d = haversine_km(lat, lon, n["lat"], n["lon"])
        if d <= radius_km:
            nearby_notes.append(dict(n, distance_km=round(d, 2)))
    nearby_notes.sort(key=lambda x: x["distance_km"])

    regions = list_offline_regions()
    covered_by = [
        r["name"] for r in regions
        if haversine_km(lat, lon, r["lat"], r["lon"]) <= r["radius_km"]
    ]

    return {
        "lat": round(lat, 6),
        "lon": round(lon, 6),
        "radius_km": radius_km,
        "offline_coverage": {
            "total_pois_in_radius": len(nearby_pois),
            "by_category": by_category,
            "downloaded_regions_covering": covered_by,
            "has_local_pack": len(nearby_pois) > 0,
        },
        "nearest_facilities": nearby_pois[:15],
        "nearby_waypoints": nearby_waypoints[:10],
        "active_hazards": active_hazards[:10],
        "nearby_field_notes": nearby_notes[:10],
    }
