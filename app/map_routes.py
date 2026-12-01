"""map_routes.py - FastAPI routes for GPS tracks, waypoints, hazards, field notes, routes, offline regions & area analysis."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel

import map_store

router = APIRouter(prefix="/api/map", tags=["map-intelligence"])


class TrackPayload(BaseModel):
    name: str = ""
    points: List[Dict[str, Any]] = []
    duration_sec: float = 0.0
    distance_m: float = 0.0
    avg_speed_kmh: float = 0.0
    max_speed_kmh: float = 0.0
    started_at: Optional[str] = None


class WaypointPayload(BaseModel):
    id: Optional[str] = None
    name: str
    category: str = "custom"
    lat: float
    lon: float
    notes: str = ""


class HazardPayload(BaseModel):
    id: Optional[str] = None
    name: str = ""
    hazard_type: str = "custom"
    severity: str = "moderate"
    status: str = "active"
    lat: float
    lon: float
    radius_m: float = 300.0
    notes: str = ""
    source: str = "User report"


class HazardStatusPayload(BaseModel):
    status: str


class FieldNotePayload(BaseModel):
    location_name: str = ""
    lat: float
    lon: float
    observation: str


class RoutePayload(BaseModel):
    name: str = "Saved Route"
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float
    distance_km: float = 0.0
    duration_min: float = 0.0
    mode: str = "driving"
    geometry: Optional[List[List[float]]] = None


# ── Tracks ───────────────────────────────────────────────────────────
@router.get("/tracks")
def get_tracks():
    return {"ok": True, "tracks": map_store.list_tracks()}


@router.post("/tracks")
def create_track(req: TrackPayload):
    t = map_store.save_track(
        name=req.name,
        points=req.points,
        duration_sec=req.duration_sec,
        distance_m=req.distance_m,
        avg_speed_kmh=req.avg_speed_kmh,
        max_speed_kmh=req.max_speed_kmh,
        started_at=req.started_at,
    )
    return {"ok": True, "track": t}


@router.delete("/tracks/{tid}")
def remove_track(tid: str):
    return {"ok": map_store.delete_track(tid)}


@router.get("/tracks/{tid}/gpx")
def export_track_gpx(tid: str):
    t = map_store.get_track(tid)
    if not t:
        return JSONResponse(status_code=404, content={"error": "Track not found"})
    gpx = map_store.track_to_gpx(t)
    return PlainTextResponse(
        gpx,
        media_type="application/gpx+xml",
        headers={"Content-Disposition": f'attachment; filename="track_{tid}.gpx"'},
    )


# ── Waypoints ────────────────────────────────────────────────────────
@router.get("/waypoints")
def get_waypoints(category: Optional[str] = None, q: Optional[str] = None):
    return {"ok": True, "waypoints": map_store.list_waypoints(category=category, query=q)}


@router.post("/waypoints")
def upsert_waypoint(req: WaypointPayload):
    w = map_store.save_waypoint(req.name, req.category, req.lat, req.lon, req.notes, wid=req.id)
    return {"ok": True, "waypoint": w}


@router.delete("/waypoints/{wid}")
def remove_waypoint(wid: str):
    return {"ok": map_store.delete_waypoint(wid)}


@router.get("/waypoints/geojson")
def export_waypoints_geojson():
    return JSONResponse(
        content=map_store.waypoints_to_geojson(),
        headers={"Content-Disposition": 'attachment; filename="chandu_waypoints.geojson"'},
    )


# ── Hazards ──────────────────────────────────────────────────────────
@router.get("/hazards")
def get_hazards(status: Optional[str] = None):
    return {"ok": True, "hazards": map_store.list_hazards(status=status)}


@router.post("/hazards")
def create_hazard(req: HazardPayload):
    h = map_store.save_hazard(
        name=req.name,
        hazard_type=req.hazard_type,
        severity=req.severity,
        lat=req.lat,
        lon=req.lon,
        radius_m=req.radius_m,
        notes=req.notes,
        source=req.source,
        status=req.status,
        hid=req.id,
    )
    return {"ok": True, "hazard": h}


@router.patch("/hazards/{hid}")
def patch_hazard(hid: str, req: HazardStatusPayload):
    return {"ok": map_store.update_hazard_status(hid, req.status)}


@router.delete("/hazards/{hid}")
def remove_hazard(hid: str):
    return {"ok": map_store.delete_hazard(hid)}


# ── Field Notebook ───────────────────────────────────────────────────
@router.get("/notes")
def get_field_notes(q: Optional[str] = None):
    return {"ok": True, "notes": map_store.list_field_notes(query=q)}


@router.post("/notes")
def create_field_note(req: FieldNotePayload):
    n = map_store.add_field_note(req.location_name, req.lat, req.lon, req.observation)
    return {"ok": True, "note": n}


@router.delete("/notes/{nid}")
def remove_field_note(nid: str):
    return {"ok": map_store.delete_field_note(nid)}


# ── Routes ───────────────────────────────────────────────────────────
@router.get("/routes")
def get_routes():
    return {"ok": True, "routes": map_store.list_routes()}


@router.post("/routes")
def create_route(req: RoutePayload):
    r = map_store.save_route(
        name=req.name,
        start_lat=req.start_lat,
        start_lon=req.start_lon,
        end_lat=req.end_lat,
        end_lon=req.end_lon,
        distance_km=req.distance_km,
        duration_min=req.duration_min,
        mode=req.mode,
        geometry=req.geometry,
    )
    return {"ok": True, "route": r}


@router.delete("/routes/{rid}")
def remove_route(rid: str):
    return {"ok": map_store.delete_route(rid)}


@router.get("/routes/{rid}/gpx")
def export_route_gpx(rid: str):
    r = map_store.get_route(rid)
    if not r:
        return JSONResponse(status_code=404, content={"error": "Route not found"})
    return PlainTextResponse(
        map_store.route_to_gpx(r),
        media_type="application/gpx+xml",
        headers={"Content-Disposition": f'attachment; filename="route_{rid}.gpx"'},
    )


# ── Offline Regions ──────────────────────────────────────────────────
@router.get("/regions")
def get_offline_regions():
    return {"ok": True, "regions": map_store.list_offline_regions()}


@router.delete("/regions/{rid}")
def remove_offline_region(rid: str):
    return {"ok": map_store.delete_offline_region(rid)}


# ── Area Analysis ────────────────────────────────────────────────────
@router.get("/analyze")
def get_area_analysis(lat: float, lon: float, radius_km: float = 12.0):
    return {"ok": True, "analysis": map_store.analyze_area(lat, lon, radius_km=radius_km)}
