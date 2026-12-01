"""main.py - FastAPI backend for Chandu AI Lab Portable Offline AI Assistant."""
import json, os, re, shutil, sys
import base64
import urllib.error
import urllib.request
from datetime import datetime
from typing import List, Optional
from pathlib import Path
from fastapi import FastAPI, File, UploadFile, Response, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("PORTABLE_ROOT", str(HERE.parent)))

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from llm import generate_response, list_live_offline_models
import context_router
import hw_detect, model_select
import events
import memory_routes
import voice_routes
import security_routes
import research_routes
import map_routes
import map_store

app = FastAPI(title="Chandu AI Lab")
events.register(app)
app.include_router(memory_routes.router)
app.include_router(voice_routes.router)
app.include_router(security_routes.router)
app.include_router(research_routes.router)
app.include_router(map_routes.router)


class DocumentExport(BaseModel):
    filename: str = "ChanduLab_Document.docx"
    title: str = ""
    content: str


class ImageRequest(BaseModel):
    prompt: str


def _safe_export_name(name: str, suffix: str) -> str:
    name = Path(name or "").name
    stem = Path(name).stem
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._")[:80] or "ChanduLab_Document"
    return stem + suffix


@app.post("/api/files/docx")
def export_docx(req: DocumentExport):
    """Turn an assistant response into a downloadable Word document."""
    from docx import Document
    from docx.shared import Pt
    doc = Document()
    if req.title.strip():
        doc.add_heading(req.title.strip()[:180], level=1)
    for block in req.content.splitlines():
        line = block.rstrip()
        if line.startswith("### "):
            doc.add_heading(line[4:], level=3)
        elif line.startswith("## "):
            doc.add_heading(line[3:], level=2)
        elif line.startswith("# "):
            doc.add_heading(line[2:], level=1)
        elif line.startswith("- ") or line.startswith("* "):
            doc.add_paragraph(line[2:], style="List Bullet")
        elif re.match(r"^\d+[.)] ", line):
            doc.add_paragraph(re.sub(r"^\d+[.)] ", "", line), style="List Number")
        elif line.startswith("```"):
            continue
        else:
            p = doc.add_paragraph()
            run = p.add_run(line)
            if "```" in req.content:
                run.font.name = "Consolas"
                run.font.size = Pt(9)
    filename = _safe_export_name(req.filename, ".docx")
    out = ROOT / "data" / "generated"
    out.mkdir(parents=True, exist_ok=True)
    path = out / filename
    doc.save(path)
    return FileResponse(str(path), filename=filename, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


@app.post("/api/generate-image")
def generate_image(req: ImageRequest):
    """Use an optional local AUTOMATIC1111 Stable Diffusion WebUI instance."""
    prompt = req.prompt.strip()
    if not prompt:
        return JSONResponse(status_code=400, content={"error": "Enter an image prompt."})
    endpoint = os.environ.get("IMAGE_GEN_URL", "http://127.0.0.1:7860").rstrip("/")
    payload = json.dumps({"prompt": prompt, "steps": 24, "width": 768, "height": 768}).encode()
    request = urllib.request.Request(endpoint + "/sdapi/v1/txt2img", data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            result = json.loads(response.read().decode("utf-8"))
        image_data = result.get("images", [])[0]
        image_bytes = base64.b64decode(image_data.split(",", 1)[-1])
    except (urllib.error.URLError, TimeoutError, ValueError, IndexError, KeyError) as exc:
        return JSONResponse(status_code=503, content={"error": "Local image generator unavailable. Install and start AUTOMATIC1111 Stable Diffusion WebUI with its API enabled, then retry.", "detail": str(exc)[:200]})
    out = ROOT / "data" / "generated"
    out.mkdir(parents=True, exist_ok=True)
    name = "image_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".png"
    (out / name).write_bytes(image_bytes)
    return {"filename": name, "url": "/generated/" + name}


@app.get("/generated/{filename}")
def get_generated_file(filename: str):
    name = Path(filename).name
    path = ROOT / "data" / "generated" / name
    if name != filename or not path.is_file():
        return JSONResponse(status_code=404, content={"error": "Generated file not found."})
    return FileResponse(str(path))

# ------------------------------------------------------------------
# Serve static files (CSS, JS if any)
# ------------------------------------------------------------------
static_dir = ROOT / "static"
if not static_dir.exists():
    static_dir = HERE / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# ------------------------------------------------------------------
# Serve main HTML UI
# ------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def serve_home():
    candidates = [
        ROOT / "templates" / "index.html",
        HERE / "static"   / "index.html",
        ROOT / "static"   / "index.html",
    ]
    for p in candidates:
        if p.exists():
            return HTMLResponse(content=p.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>UI not found. Check templates/index.html</h1>", status_code=404)

@app.get("/favicon.ico")
def favicon(): return Response(status_code=204)

@app.get("/health")
def health(): return {"ok": True}

# ------------------------------------------------------------------
# Direct Chat / Tags compatibility endpoints
# ------------------------------------------------------------------
@app.get("/api/tags")
def api_tags():
    live = list_live_offline_models()
    if live:
        return {"models": [{"name": m} for m in live]}
    cfg_file = ROOT / "config" / "models.json"
    if cfg_file.exists():
        try:
            cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
            installed = [
                m for m in cfg.get("installed_offline_models", [])
                if "embed" not in m.lower() and "cloud" not in m.lower()
            ]
            if installed:
                return {"models": [{"name": m} for m in installed]}
        except Exception:
            pass
    return {
        "models": [
            {"name": "gemma3:latest"},
            {"name": "qwen3:14b"},
            {"name": "gemma3:4b"},
        ]
    }

@app.post("/api/chat")
async def api_chat_proxy(req: Request):
    import time
    try:
        data = await req.json()
    except Exception:
        data = {}
    model = data.get("model")
    task = data.get("task", "chat")
    target_lang = data.get("target_lang", "Tamil")
    messages = data.get("messages", [])
    lat = data.get("lat")
    lon = data.get("lon")
    map_context = data.get("map_context")
    user_msg = messages[-1]["content"] if messages else ""
    history = messages[:-1] if len(messages) > 1 else []

    # Unified offline intent + local context routing (Memory, Survival Vault, Facilities, Research, Map Intelligence)
    routed = context_router.build_offline_context(ROOT, user_msg, task=task, lat=lat, lon=lon, map_context=map_context)
    intent = routed["intent"]
    effective_task = intent["effective_task"]
    context_blocks = list(routed["context_blocks"])
    sources = list(routed["sources"])
    extra_sys_ctx = routed["extra_system_context"]

    # Brain Event Bus
    events.new_task(task)
    events.emit("router", "done", mode=effective_task)

    if task == "chat":
        events.emit("memory", "done", turns=len(history))
    elif task == "translate":
        events.emit("translator", "done", language=target_lang)
    elif task == "survival" or intent["is_survival"]:
        events.emit("vault", "done", query=user_msg[:60])
    if any(s.get("file") in ("emergency_facilities.json", "Map Intelligence (SQLite)") for s in sources):
        events.emit("map_intel", "done", sources=len(sources), coords=f"{lat},{lon}" if lat is not None else "local")

    # Search uploaded RAG documents (fixed MiniLM/E5 score threshold; only skip pure greetings & translate/summarize)
    if task in ("rag", "chat", "survival") and not intent["is_greeting"] and not intent["is_realtime"]:
        try:
            import rag
            t_rag = time.time()
            events.emit("embedder", "start", model="all-MiniLM-L6-v2")
            hits = rag.search(user_msg)
            ms_embed = round((time.time() - t_rag) * 1000)
            events.emit("embedder", "done", ms=ms_embed)
            events.emit("index", "done", query=user_msg[:50])
            chat_rag_threshold = max(rag.MIN_SCORE + 0.08, 0.28)
            if hits and (task == "rag" or float(hits[0].get("score", 0)) >= chat_rag_threshold):
                events.emit("retriever", "done", hits=[{"file": h["file"], "page": h["page"], "score": round(float(h["score"]), 2), "text": h["text"][:120]} for h in hits])
                for h in hits:
                    idx = len(sources) + 1
                    context_blocks.append(f"[{idx}] ({h['file']}, page {h['page']})\n{h['text']}")
                    sources.append({"file": h["file"], "page": h["page"], "score": h["score"]})
            else:
                events.emit("retriever", "done", hits=[])
                if task == "rag":
                    events.emit("output", "done")
                    def not_found_stream():
                        yield json.dumps({
                            "message": {
                                "role": "assistant",
                                "content": "Not found in your documents. Please upload relevant files first."
                            },
                            "sources": []
                        }) + "\n"
                    return StreamingResponse(not_found_stream(), media_type="application/x-ndjson")
        except Exception as e:
            events.emit("retriever", "error", error=str(e))

    context = "\n\n".join(context_blocks)

    def event_stream():
        events.emit("llm", "start", model=model or "default")
        token_count = 0
        t0 = time.time()
        first = True
        try:
            for chunk in generate_response(
                user_msg,
                history,
                task=effective_task,
                context=context,
                model=model,
                target_lang=target_lang,
                extra_system_context=extra_sys_ctx,
            ):
                token_count += 1
                events.emit("llm", "token")
                payload = {"message": {"role": "assistant", "content": chunk}}
                if first and sources:
                    payload["sources"] = sources
                    first = False
                yield json.dumps(payload) + "\n"
            duration_ms = round((time.time() - t0) * 1000)
            tps = round(token_count / max(time.time() - t0, 0.05), 1)
            events.emit("llm", "done", tokens=token_count, tps=tps, duration_ms=duration_ms)
            events.emit("output", "done", duration_ms=duration_ms)
        except Exception as e:
            events.emit("llm", "error", error=str(e))
            events.emit("output", "error", error=str(e))

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")

# ------------------------------------------------------------------
# Hardware + model info (used by frontend to get live model list)
# ------------------------------------------------------------------
@app.get("/hardware")
def hardware():
    # Always perform fresh detection with fallback to last_run.json
    try:
        hw = hw_detect.detect(ROOT)
        plan = model_select.choose(hw, ROOT)
        data = {"hw": hw, "plan": plan}
    except Exception as e:
        run_file = ROOT / "data" / "last_run.json"
        data = {}
        if run_file.exists():
            try:
                data = json.loads(run_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        if "hw" not in data:
            data = {"error": str(e)}

    # ---- Determine installed offline models (exclude embed & cloud models) ----
    cfg_file = ROOT / "config" / "models.json"
    installed = []
    live_models = list_live_offline_models()
    if live_models:
        installed = list(live_models)
    if cfg_file.exists():
        try:
            cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
            for m in cfg.get("installed_offline_models", []):
                low = m.lower()
                if "embed" in low or "cloud" in low:
                    continue
                if not live_models and m not in installed:
                    installed.append(m)
        except Exception:
            pass

    if not installed:
        installed = ["gemma3:latest", "qwen3:14b", "gemma3:4b", "llama3:latest", "mistral:latest"]

    plan_model = data.get("plan", {}).get("ollama_model")
    preferred = data.get("preferred_model")
    if not preferred or preferred not in installed:
        if plan_model and plan_model in installed:
            preferred = plan_model
        else:
            preferred = installed[0]

    data["installed_models"] = installed
    data["preferred_model"]  = preferred

    # Broadcast to event bus for brain visualizer
    hw_info = data.get("hw", {})
    cpu_label = f"{hw_info.get('cpu_name', 'Local CPU')} ({hw_info.get('cpu_cores', 4)}C/{hw_info.get('cpu_threads', 8)}T)"
    ram_label = f"{hw_info.get('ram_available_gb', 0)}GB / {hw_info.get('ram_total_gb', 0)}GB ({hw_info.get('memory_pressure_pct', 0)}% used)"
    gpu_data = hw_info.get("gpu")
    gpu_label = f"{gpu_data['name']} ({gpu_data['vram_gb']}GB VRAM)" if gpu_data else "CPU Inference Mode"
    disk_data = hw_info.get("disk", {})
    disk_label = f"{disk_data.get('free_gb', 0)}GB free"

    events.emit("hardware", "done", cpu=cpu_label, ram=ram_label, gpu=gpu_label, disk=disk_label)
    events.emit("loader", "done", model=data["preferred_model"], tier=data.get("plan", {}).get("tier", "standard"))

    return data

# ------------------------------------------------------------------
# Request schema
# ------------------------------------------------------------------
class Query(BaseModel):
    message: str
    history: list = []
    model:   str  = None
    target_lang: str = "Tamil"

def _stream(task, q, context="", headers=None):
    import time
    events.new_task(task)
    events.emit("router", "done", mode=task)
    if task == "chat":
        events.emit("memory", "done", turns=len(q.history))
    elif task == "translate":
        events.emit("translator", "done", language=getattr(q, "target_lang", "Tamil"))
    elif task == "survival":
        events.emit("vault", "done", query=q.message[:60])

    def gen():
        events.emit("llm", "start", model=q.model or "default")
        token_count = 0
        t0 = time.time()
        try:
            for chunk in generate_response(q.message, q.history, task, context, model=q.model, target_lang=getattr(q, "target_lang", "Tamil")):
                token_count += 1
                events.emit("llm", "token")
                yield chunk
            duration_ms = round((time.time() - t0) * 1000)
            tps = round(token_count / max(time.time() - t0, 0.05), 1)
            events.emit("llm", "done", tokens=token_count, tps=tps, duration_ms=duration_ms)
            events.emit("output", "done", duration_ms=duration_ms)
        except Exception as e:
            events.emit("llm", "error", error=str(e))
            events.emit("output", "error", error=str(e))

    return StreamingResponse(
        gen(),
        media_type="text/plain; charset=utf-8",
        headers=headers or {},
    )

# ------------------------------------------------------------------
# Inference endpoints
# ------------------------------------------------------------------
@app.post("/chat")
def chat(q: Query):      return _stream("chat",      q)

@app.post("/translate")
def translate(q: Query): return _stream("translate",  q)

@app.post("/summarize")
def summarize(q: Query): return _stream("summarize",  q)

@app.post("/survival")
def survival(q: Query):  return _stream("survival",   q)

# ------------------------------------------------------------------
# Off-grid Community Bulletin Board (Mesh LAN)
# ------------------------------------------------------------------
class BulletinPost(BaseModel):
    name: str = "Anonymous"
    category: str = "SOS"  # SOS, Medical, Shelter, Resource, Info
    location: str = ""
    message: str
    contact: str = ""

@app.get("/api/bulletin")
def get_bulletin():
    b_file = ROOT / "data" / "bulletin.json"
    if not b_file.exists():
        return {"posts": []}
    try:
        return {"posts": json.loads(b_file.read_text(encoding="utf-8"))}
    except Exception:
        return {"posts": []}

@app.post("/api/bulletin")
def add_bulletin(post: BulletinPost):
    import time
    b_file = ROOT / "data" / "bulletin.json"
    b_file.parent.mkdir(parents=True, exist_ok=True)
    posts = []
    if b_file.exists():
        try:
            posts = json.loads(b_file.read_text(encoding="utf-8"))
        except Exception:
            posts = []
    new_entry = {
        "id": int(time.time() * 1000),
        "name": (post.name or "Anonymous").strip(),
        "category": post.category,
        "location": (post.location or "").strip(),
        "message": (post.message or "").strip(),
        "contact": (post.contact or "").strip(),
        "time": time.strftime("%Y-%m-%d %H:%M:%S")
    }
    posts.insert(0, new_entry)
    posts = posts[:100]  # keep latest 100
    b_file.write_text(json.dumps(posts, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "post": new_entry}

# ------------------------------------------------------------------
# Offline Map Emergency Facilities & Tiles
# ------------------------------------------------------------------
@app.get("/api/map/facilities")
def get_map_facilities(lat: Optional[float] = None, lon: Optional[float] = None, category: Optional[str] = None):
    poi_file = ROOT / "data" / "map_poi" / "emergency_facilities.json"
    facilities = []
    if poi_file.exists():
        try:
            data = json.loads(poi_file.read_text(encoding="utf-8"))
            facilities = data.get("facilities", [])
        except Exception:
            pass
            
    if category:
        cat_lower = category.lower().strip()
        terms = [t for t in re.split(r'[\s,;|/]+', cat_lower) if len(t) > 2]
        facilities = [
            f for f in facilities
            if (f.get("category", "").lower() in cat_lower)
            or (cat_lower in f.get("category", "").lower())
            or (any(t in f.get("category", "").lower() or t in f.get("name", "").lower() or t in f.get("city", "").lower() for t in terms) if terms else False)
        ]

    if lat is not None and lon is not None:
        import math
        def dist(f):
            dlat = math.radians(f["lat"] - lat)
            dlon = math.radians(f["lon"] - lon)
            a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat)) * math.cos(math.radians(f["lat"])) * math.sin(dlon / 2)**2
            return 6371 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        facilities = sorted(facilities, key=dist)

    return {"ok": True, "count": len(facilities), "facilities": facilities}


class OfflinePoiSyncRequest(BaseModel):
    lat: float
    lon: float
    radius_km: float = 15.0
    label: str = ""


@app.post("/api/map/facilities/sync")
def sync_offline_facilities(req: OfflinePoiSyncRequest):
    """One-time online download of real OpenStreetMap POIs around (lat, lon) into emergency_facilities.json for 100% offline use."""
    import math as _math
    import urllib.parse

    if not (-90 <= req.lat <= 90 and -180 <= req.lon <= 180):
        return JSONResponse(status_code=400, content={"ok": False, "error": "Invalid coordinates."})

    radius_km = max(2.0, min(req.radius_km, 35.0))
    dlat = radius_km / 111.0
    dlon = radius_km / max(111.0 * _math.cos(_math.radians(req.lat)), 15.0)
    # Photon bbox order: minLon,minLat,maxLon,maxLat
    bbox_photon = f"{req.lon - dlon:.5f},{req.lat - dlat:.5f},{req.lon + dlon:.5f},{req.lat + dlat:.5f}"

    category_queries = [
        ("hospital",     "hospital",     "amenity:hospital",       40),
        ("clinic",       "clinic",       "amenity:clinic",         25),
        ("pharmacy",     "pharmacy",     "amenity:pharmacy",       25),
        ("shelter",      "shelter",      "amenity:shelter",        15),
        ("police",       "police",       "amenity:police",         20),
        ("fire_station", "fire",         "amenity:fire_station",   10),
        ("water",        "water",        "amenity:drinking_water", 15),
        ("grocery",      "supermarket",  "shop:supermarket",       25),
        ("fuel",         "fuel",         "amenity:fuel",           25),
    ]

    poi_file = ROOT / "data" / "map_poi" / "emergency_facilities.json"
    poi_file.parent.mkdir(parents=True, exist_ok=True)
    existing = []
    if poi_file.exists():
        try:
            existing = json.loads(poi_file.read_text(encoding="utf-8")).get("facilities", [])
        except Exception:
            existing = []

    seen = {
        (f.get("name", "").strip().lower(), round(float(f.get("lat", 0)), 4), round(float(f.get("lon", 0)), 4))
        for f in existing
    }

    added = 0
    cat_counts = {}
    ok_calls = 0
    last_err = ""

    for cat, qword, osm_tag, limit in category_queries:
        params = urllib.parse.urlencode({
            "q": qword,
            "osm_tag": osm_tag,
            "bbox": bbox_photon,
            "lat": f"{req.lat:.5f}",
            "lon": f"{req.lon:.5f}",
            "limit": str(limit),
        })
        url = f"https://photon.komoot.io/api/?{params}"
        try:
            request = urllib.request.Request(
                url,
                headers={"User-Agent": "ChanduAILab-OfflineSync/1.0", "Accept": "application/json"},
            )
            with urllib.request.urlopen(request, timeout=10) as resp:
                payload = json.loads(resp.read().decode("utf-8", "ignore"))
            ok_calls += 1
            for feat in payload.get("features", []):
                props = feat.get("properties") or {}
                coords = (feat.get("geometry") or {}).get("coordinates") or []
                if len(coords) < 2:
                    continue
                lon_v, lat_v = float(coords[0]), float(coords[1])
                name = (props.get("name") or "").strip()
                if not name:
                    continue
                key = (name.lower(), round(lat_v, 4), round(lon_v, 4))
                if key in seen:
                    continue
                seen.add(key)
                city = (
                    props.get("city")
                    or props.get("district")
                    or props.get("locality")
                    or props.get("county")
                    or req.label.strip()
                    or "Local Area"
                )
                entry = {
                    "name": name,
                    "category": cat,
                    "lat": round(lat_v, 6),
                    "lon": round(lon_v, 6),
                    "city": city,
                    "emergency": cat in ("hospital", "clinic", "shelter", "police", "fire_station", "water"),
                }
                existing.append(entry)
                added += 1
                cat_counts[cat] = cat_counts.get(cat, 0) + 1
        except Exception as exc:
            last_err = str(exc)

    if ok_calls == 0:
        return JSONResponse(
            status_code=503,
            content={"ok": False, "error": f"Could not reach OpenStreetMap POI service (internet required for one-time sync): {last_err[:160]}"},
        )

    poi_file.write_text(json.dumps({"facilities": existing}, indent=2, ensure_ascii=False), encoding="utf-8")
    region = map_store.record_offline_region(
        name=req.label.strip() or f"Area ({req.lat:.3f}, {req.lon:.3f})",
        lat=req.lat,
        lon=req.lon,
        radius_km=round(radius_km, 1),
        poi_count=added,
        categories=cat_counts,
    )
    return {
        "ok": True,
        "added": added,
        "total": len(existing),
        "radius_km": round(radius_km, 1),
        "categories": cat_counts,
        "region": region,
    }

# ------------------------------------------------------------------
# Offline Survival Knowledge Vault & Handbook
# ------------------------------------------------------------------
@app.get("/api/survival/knowledge")
def get_survival_knowledge():
    k_file = ROOT / "data" / "survival_vault" / "survival_database.json"
    if k_file.exists():
        try:
            return json.loads(k_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"sections": []}

@app.get("/api/survival/handbook")
def download_survival_handbook():
    candidates = [
        ROOT / "data" / "uploads" / "emergency_survival_guide.md",
        ROOT / "data" / "survival_vault" / "emergency_survival_guide.md"
    ]
    for c in candidates:
        if c.exists():
            return FileResponse(
                str(c),
                media_type="text/markdown",
                filename="Offline_Disaster_Survival_Handbook.md"
            )
    # If not found, return generated handbook from database
    k_file = ROOT / "data" / "survival_vault" / "survival_database.json"
    if k_file.exists():
        return FileResponse(
            str(k_file),
            media_type="application/json",
            filename="Survival_Database.json"
        )
    return JSONResponse(status_code=404, content={"error": "Handbook not found"})

# ------------------------------------------------------------------
# Document upload & RAG
# ------------------------------------------------------------------
@app.post("/upload")
def upload(file: UploadFile = File(...)):
    import rag
    dest = ROOT / "data" / "uploads"
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / Path(file.filename).name
    with open(path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    chunks = rag.add_document(path)
    return {"file": path.name, "chunks": chunks}

@app.post("/upload-multiple")
def upload_multiple(files: List[UploadFile] = File(...)):
    import rag
    dest = ROOT / "data" / "uploads"
    dest.mkdir(parents=True, exist_ok=True)
    uploaded = []
    saved_paths = []
    for f in files:
        path = dest / Path(f.filename).name
        with open(path, "wb") as out_f:
            shutil.copyfileobj(f.file, out_f)
        saved_paths.append(path)
    total_chunks = rag.add_documents(saved_paths)
    return {"files": [f.filename for f in files], "total_chunks": total_chunks}

class CompareDocsRequest(BaseModel):
    file1: str
    file2: str
    question: str

@app.post("/compare-docs")
def compare_docs(req: CompareDocsRequest):
    import rag
    dest = ROOT / "data" / "uploads"
    p1 = dest / req.file1
    p2 = dest / req.file2
    if not p1.exists() or not p2.exists():
        return JSONResponse(status_code=404, content={"error": "One or both document files not found in uploads."})
    res = rag.compare_documents(p1, p2, req.question)
    return res

@app.post("/ask-docs")
def ask_docs(q: Query):
    import rag, time
    events.new_task("rag")
    events.emit("router", "done", mode="rag")
    events.emit("embedder", "start", model="all-MiniLM-L6-v2")
    t_start = time.time()
    hits = rag.search(q.message)
    ms = round((time.time() - t_start) * 1000)
    events.emit("embedder", "done", ms=ms)
    events.emit("index", "done", query=q.message[:50])
    if not hits:
        events.emit("retriever", "done", hits=[])
        events.emit("output", "done")
        return StreamingResponse(
            iter(["Not found in your documents. Please upload relevant files first."]),
            media_type="text/plain; charset=utf-8",
        )
    events.emit("retriever", "done", hits=[{"file": h["file"], "page": h["page"], "score": round(float(h["score"]), 2), "text": h["text"][:120]} for h in hits])
    ctx = "\n\n".join(
        f"[{i+1}] ({h['file']}, page {h['page']})\n{h['text']}"
        for i, h in enumerate(hits)
    )
    src_header = json.dumps([
        {"file": h["file"], "page": h["page"], "score": h["score"]} for h in hits
    ])
    return _stream("rag", q, ctx, {"X-Sources": src_header})

@app.get("/docs-list")
def docs_list():
    """Return list of files already uploaded / indexed."""
    store_meta = ROOT / "data" / "index" / "meta.json"
    if not store_meta.exists():
        return {"files": []}
    try:
        meta = json.loads(store_meta.read_text("utf-8"))
        files = list({m["file"] for m in meta})
        return {"files": files}
    except Exception:
        return {"files": []}

@app.delete("/docs/{filename}")
def delete_doc(filename: str):
    """Remove a document from the RAG index."""
    import rag
    vp = rag.STORE / "vectors.npy"
    mp = rag.STORE / "meta.json"
    if not vp.exists() or not mp.exists():
        return {"deleted": False, "reason": "no index"}
    try:
        import numpy as np
        meta_all = json.loads(mp.read_text("utf-8"))
        vecs_all = __import__("numpy").load(str(vp))
        keep = [i for i, m in enumerate(meta_all) if m["file"] != filename]
        if len(keep) == len(meta_all):
            return {"deleted": False, "reason": "file not found in index"}
        new_meta = [meta_all[i] for i in keep]
        new_vecs = vecs_all[keep]
        mp.write_text(json.dumps(new_meta, ensure_ascii=False), "utf-8")
        __import__("numpy").save(str(vp), new_vecs)
        # Also delete the uploaded file
        ul = ROOT / "data" / "uploads" / filename
        if ul.exists():
            ul.unlink()
        return {"deleted": True, "file": filename}
    except Exception as e:
        return {"deleted": False, "reason": str(e)}
