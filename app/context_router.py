"""context_router.py - Unified 100% offline context assembly & intent routing.

Connects all local Chandu AI Lab knowledge stores directly to chat & survival:
  1. Uploaded RAG documents (with proper MiniLM/E5 threshold)
  2. Preloaded Survival Knowledge Vault (data/survival_vault/survival_database.json)
  3. Offline Emergency Facilities (data/map_poi/emergency_facilities.json)
  4. Offline Saved Research Pages (data/saved_pages/)
  5. User Long-Term Memory Facts & Project Notes (data/memory/)
"""

import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


_GREETING_RE = re.compile(
    r"^\s*(hi|hello|hey|hola|namaste|vanakkam|yo|sup|good\s+(morning|afternoon|evening)|"
    r"who\s+are\s+you|what\s+can\s+you\s+do)[!.,?\s]*$",
    re.IGNORECASE,
)

_REALTIME_RE = re.compile(
    r"\b(today'?s?|current|live|right\s+now|latest|this\s+week'?s?)\b.*\b("
    r"gold\s+price|silver\s+price|stock\s+price|share\s+price|bitcoin|btc|crypto|"
    r"exchange\s+rate|dollar\s+rate|weather|temperature|forecast|news|score|match|petrol\s+price|diesel\s+price"
    r")\b|\b(gold\s+price|stock\s+price|live\s+weather|breaking\s+news)\b",
    re.IGNORECASE,
)

_CODING_RE = re.compile(
    r"\b(write\s+(a\s+)?(working\s+)?code|index\.html|html\s+file|python\s+script|"
    r"javascript|typescript|react|css|sql\s+query|function\s+to|debug|fix\s+this\s+bug|"
    r"algorithm|api\s+endpoint|frontend\s+design|calculator\s+code|code\s+for)\b",
    re.IGNORECASE,
)

_TRANSLATE_RE = re.compile(
    r"\btranslate\b.*\b(?:to|in|into)\s+(tamil|hindi|telugu|malayalam|urdu|japanese|mandarin|chinese|english)\b",
    re.IGNORECASE,
)

_FACILITY_RE = re.compile(
    r"\b(nearest|nearby|closest|find|locate|where\s+(?:is|are))\b.*\b("
    r"hospitals?|clinics?|doctors?|medical|shelters?|relief\s+camps?|evacuation|"
    r"water\s+hubs?|potable\s+water|drinking\s+water|pharmac(?:y|ies)|police|fire\s+stations?|grocer(?:y|ies)|fuel"
    r")\b|\b(hospitals?|shelters?|clinics?|pharmac(?:y|ies))\s+(near|around|in)\b",
    re.IGNORECASE,
)

_COORD_RE = re.compile(r"(-?\d{1,2}\.\d{3,})\s*,\s*(-?\d{1,3}\.\d{3,})")

_SURVIVAL_TERMS = {
    "tourniquet", "bleeding", "arterial", "cpr", "chest", "compression", "ors",
    "rehydration", "dehydration", "burn", "burns", "hypothermia", "shock",
    "boil", "boiling", "bleach", "purify", "purification", "sodis", "disinfect",
    "edibility", "edible", "plant", "plants", "foraging", "mushroom", "toxic",
    "battery", "12v", "solar", "panel", "radio", "frequency", "frequencies",
    "vhf", "ham", "noaa", "morse", "sos", "shadow-stick", "compass", "triage",
    "first aid", "first-aid", "survival", "disaster", "emergency", "evacuation",
}


def _tokens(text: str) -> List[str]:
    return [t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 1]


def detect_intent(message: str, task: str = "chat") -> Dict[str, Any]:
    """Classify user query to pick the right task prompt and local context sources."""
    msg = (message or "").strip()
    low = msg.lower()

    is_greeting = bool(_GREETING_RE.match(msg))
    is_realtime = bool(_REALTIME_RE.search(msg))
    is_facility = bool(_FACILITY_RE.search(msg))
    is_survival = task == "survival" or any(term in low for term in _SURVIVAL_TERMS)

    effective_task = task
    detected_lang = None

    if task == "chat" and not is_greeting:
        m_tr = _TRANSLATE_RE.search(msg)
        if m_tr:
            detected_lang = m_tr.group(1).capitalize()
        elif _CODING_RE.search(msg):
            effective_task = "coding"

    return {
        "effective_task": effective_task,
        "detected_lang": detected_lang,
        "is_greeting": is_greeting,
        "is_realtime": is_realtime,
        "is_facility": is_facility,
        "is_survival": is_survival,
    }


def search_survival_vault(root: Path, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
    """Search data/survival_vault/survival_database.json using keyword overlap."""
    k_file = root / "data" / "survival_vault" / "survival_database.json"
    if not k_file.exists():
        return []
    try:
        data = json.loads(k_file.read_text(encoding="utf-8"))
    except Exception:
        return []

    q_toks = set(_tokens(query))
    if not q_toks:
        return []

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for sec in data.get("sections", []):
        sec_title = sec.get("title", "")
        for item in sec.get("items", []):
            blob = " ".join([
                sec_title,
                item.get("name", ""),
                " ".join(item.get("steps", [])),
                item.get("warnings", ""),
            ])
            item_toks = set(_tokens(blob))
            overlap = q_toks & item_toks
            if not overlap:
                continue
            # Weight title/name matches higher
            name_toks = set(_tokens(item.get("name", "") + " " + sec_title))
            score = len(overlap) / len(q_toks) + 0.5 * (len(q_toks & name_toks) / len(q_toks))
            if score >= 0.30:
                scored.append((score, {
                    "section": sec_title,
                    "name": item.get("name", ""),
                    "steps": item.get("steps", []),
                    "warnings": item.get("warnings", ""),
                    "score": round(score, 3),
                }))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:top_k]]


def search_offline_facilities(
    root: Path,
    query: str,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    top_k: int = 6,
) -> List[Dict[str, Any]]:
    """Search data/map_poi/emergency_facilities.json by category, city, and optional coordinates."""
    poi_file = root / "data" / "map_poi" / "emergency_facilities.json"
    if not poi_file.exists():
        return []
    try:
        facilities = json.loads(poi_file.read_text(encoding="utf-8")).get("facilities", [])
    except Exception:
        return []

    low = (query or "").lower()

    # Match one or more requested categories (supports multi-category queries like "hospitals, clinics, pharmacies, fuel")
    requested_cats = set()
    if any(w in low for w in ("hospital", "emergency room")):
        requested_cats.add("hospital")
    if any(w in low for w in ("clinic", "doctor", "medical")):
        requested_cats.update({"clinic", "hospital"})
    if any(w in low for w in ("pharmac", "chemist", "medicine")):
        requested_cats.add("pharmacy")
    if any(w in low for w in ("shelter", "relief", "evacuation", "refuge", "camp")):
        requested_cats.add("shelter")
    if "police" in low:
        requested_cats.add("police")
    if "fire" in low:
        requested_cats.add("fire_station")
    if any(w in low for w in ("water", "potable", "drinking")):
        requested_cats.add("water")
    if any(w in low for w in ("grocer", "supermarket", "food")):
        requested_cats.add("grocery")
    if any(w in low for w in ("fuel", "petrol", "diesel", "gas station")):
        requested_cats.add("fuel")

    filtered = [
        f for f in facilities
        if (not requested_cats or f.get("category", "").lower() in requested_cats)
    ]
    if not filtered:
        filtered = facilities

    # Prefer city match if the user named a city
    city_matches = [f for f in filtered if f.get("city") and f["city"].lower() in low]
    if city_matches:
        filtered = city_matches

    # Sort by haversine distance if coordinates are available
    if lat is not None and lon is not None:
        def _dist_km(f: Dict[str, Any]) -> float:
            dlat = math.radians(f["lat"] - lat)
            dlon = math.radians(f["lon"] - lon)
            a = (
                math.sin(dlat / 2) ** 2
                + math.cos(math.radians(lat))
                * math.cos(math.radians(f["lat"]))
                * math.sin(dlon / 2) ** 2
            )
            return 6371.0 * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))

        enriched = []
        for f in filtered:
            item = dict(f)
            item["distance_km"] = round(_dist_km(f), 1)
            enriched.append(item)
        enriched.sort(key=lambda x: x["distance_km"])
        return enriched[:top_k]

    return filtered[:top_k]


def gather_memory_context(query: str) -> str:
    """Gather stored user facts and relevant project notes from local memory."""
    parts: List[str] = []
    try:
        import memory

        facts = memory.list_facts()
        if facts:
            fact_lines = [f"- {f['fact']}" for f in facts[-8:] if f.get("fact")]
            if fact_lines:
                parts.append("Known User Facts (Local Memory):\n" + "\n".join(fact_lines))

        # Check relevant projects
        matched_projects = []
        if query.strip():
            res = memory.search_all(query, top_k=2)
            for p in res.get("projects", []):
                proj = memory.get_project(p.get("id") or p.get("name", ""))
                if proj:
                    matched_projects.append(proj)

        if matched_projects:
            proj_lines = []
            for p in matched_projects[:2]:
                notes = "; ".join(p.get("notes", [])[:5])
                decisions = "; ".join(p.get("decisions", [])[:3])
                ctx = (p.get("context") or "").strip()
                details = " | ".join(x for x in (ctx, f"Notes: {notes}" if notes else "", f"Decisions: {decisions}" if decisions else "") if x)
                if details:
                    proj_lines.append(f"- Project '{p.get('name', 'Unnamed')}': {details}")
            if proj_lines:
                parts.append("Relevant Local Project Memory:\n" + "\n".join(proj_lines))
    except Exception:
        pass

    return "\n\n".join(parts)


_GEO_CONTEXT_RE = re.compile(
    r"\b(waypoint|waypoints|hazard|hazards|flood\s+zone|fire\s+zone|field\s+note|field\s+notes|"
    r"my\s+notes|this\s+area|this\s+location|this\s+region|offline\s+map|map\s+data|"
    r"route\s+guidance|active\s+route|terrain|geographic|facilities\s+(?:near|around|here))\b",
    re.IGNORECASE,
)


def build_offline_context(
    root: Path,
    message: str,
    task: str = "chat",
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    map_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Assemble all relevant offline context blocks, citations, and routing hints."""
    intent = detect_intent(message, task)
    context_blocks: List[str] = []
    sources: List[Dict[str, Any]] = []
    system_notes: List[str] = []

    # Extract coordinates from prompt or map_context if lat/lon not explicitly supplied
    if lat is None or lon is None:
        m_coord = _COORD_RE.search(message or "")
        if m_coord:
            try:
                lat, lon = float(m_coord.group(1)), float(m_coord.group(2))
            except ValueError:
                pass
    if (lat is None or lon is None) and isinstance(map_context, dict):
        if map_context.get("lat") is not None and map_context.get("lon") is not None:
            try:
                lat, lon = float(map_context["lat"]), float(map_context["lon"])
            except Exception:
                pass

    is_geo_query = intent["is_facility"] or bool(_GEO_CONTEXT_RE.search(message or "")) or bool(map_context and map_context.get("from_map"))

    # 1. Memory facts & relevant projects (always lightweight & local)
    if task in ("chat", "coding", "survival") and not intent["is_greeting"]:
        mem_ctx = gather_memory_context(message)
        if mem_ctx:
            system_notes.append(mem_ctx)

    # 2. Honest offline guardrail for real-time internet queries
    if intent["is_realtime"]:
        system_notes.append(
            "OFFLINE NOTICE: The user is asking for real-time/live internet data (such as today's prices, weather, or live news). "
            "You are running 100% OFFLINE with NO internet connection. Do NOT guess or state outdated figures as current. "
            "Explicitly state that live data is unavailable offline, and offer useful offline guidance if applicable."
        )

    # 3. Inline translation hint in chat mode
    if intent["detected_lang"]:
        system_notes.append(
            f"The user asked for a translation into {intent['detected_lang']}. "
            f"Provide an accurate, natural translation in authentic {intent['detected_lang']} script, "
            "and optionally a short pronunciation guide if helpful."
        )

    # 4. Survival Vault protocols (for survival mode OR survival-related questions in chat)
    if intent["is_survival"] and not intent["is_greeting"]:
        vault_hits = search_survival_vault(root, message, top_k=3)
        for v in vault_hits:
            idx = len(sources) + 1
            steps_txt = "\n".join(f"  - {s}" for s in v["steps"])
            warn_txt = f"\n  WARNING: {v['warnings']}" if v.get("warnings") else ""
            context_blocks.append(
                f"[{idx}] (Offline Survival Vault — {v['section']}: {v['name']})\n{steps_txt}{warn_txt}"
            )
            sources.append({
                "file": f"Survival Vault: {v['name']}",
                "page": 1,
                "score": v["score"],
            })

    # 5. Offline Emergency Facilities + Grounded Geographic Intelligence (Phase 5)
    if is_geo_query:
        system_notes.append(
            "GEOGRAPHIC GROUNDING RULE: Distinguish clearly between (a) verified local map/database facts in [LOCAL CONTEXT] "
            "and (b) general safety advice. If verified map data does not confirm a specific place, open/closed status, or road condition, "
            "explicitly state: 'I don't have verified information about this location. The map data currently available does not confirm this.'"
        )

    if intent["is_facility"]:
        facs = search_offline_facilities(root, message, lat=lat, lon=lon, top_k=10)
        if facs:
            idx = len(sources) + 1
            lines = []
            for f in facs:
                dist_part = f" | {f['distance_km']} km away" if "distance_km" in f else ""
                extra = f" | {f['beds']} beds" if f.get("beds") else (f" | capacity {f['capacity']}" if f.get("capacity") else "")
                lines.append(
                    f"  - {f['name']} ({f.get('city', 'Unknown')}) — {f.get('category', 'facility')}{extra}{dist_part} "
                    f"[Lat {f['lat']}, Lon {f['lon']}]"
                )
            loc_note = (
                f"Sorted by distance from ({lat:.4f}, {lon:.4f})."
                if (lat is not None and lon is not None)
                else "User GPS coordinates were not supplied; list these preloaded offline facilities and mention they can open the Offline Map tab or share their city/coordinates for exact distance routing."
            )
            context_blocks.append(
                f"[{idx}] (Offline Emergency Facilities Database — emergency_facilities.json)\n{loc_note}\n"
                + "\n".join(lines)
            )
            sources.append({
                "file": "emergency_facilities.json",
                "page": 1,
                "score": 0.95,
            })

    # 5b. SQLite Map Intelligence (Waypoints, Active Hazards, Field Notes, Offline Regions, Active Route)
    if is_geo_query and lat is not None and lon is not None:
        try:
            import map_store
            analysis = map_store.analyze_area(lat, lon, radius_km=15.0)
            geo_lines = [
                f"Location: ({lat:.5f}, {lon:.5f}) | Offline POIs within 15 km: {analysis['offline_coverage']['total_pois_in_radius']} "
                f"({analysis['offline_coverage']['by_category']})"
            ]
            if analysis["offline_coverage"]["downloaded_regions_covering"]:
                geo_lines.append("Downloaded Offline Regions Covering Area: " + ", ".join(analysis["offline_coverage"]["downloaded_regions_covering"]))
            if isinstance(map_context, dict) and map_context.get("active_route"):
                rt = map_context["active_route"]
                geo_lines.append(
                    f"Active Route on Map: To {rt.get('name', 'Destination')} — {rt.get('distance_km', '?')} km, "
                    f"bearing {rt.get('bearing', '?')}, mode {rt.get('mode', 'driving')}."
                )
            if analysis["nearest_facilities"] and not intent["is_facility"]:
                geo_lines.append("Nearest Verified Offline Facilities (within 15 km):")
                for f in analysis["nearest_facilities"][:10]:
                    geo_lines.append(
                        f"  - {f['name']} ({f.get('city', '')}) — {f.get('category', 'facility')} | {f['distance_km']} km away [{f['lat']}, {f['lon']}]"
                    )
            if analysis["active_hazards"]:
                geo_lines.append("Active User-Marked Hazards:")
                for h in analysis["active_hazards"][:5]:
                    geo_lines.append(f"  - [{h['severity'].upper()}] {h['name']} ({h['hazard_type']}) — {h['distance_km']} km away, radius {int(h['radius_m'])}m. Notes: {h['notes'] or 'None'}")
            if analysis["nearby_waypoints"]:
                geo_lines.append("Saved User Waypoints Nearby:")
                for w in analysis["nearby_waypoints"][:5]:
                    geo_lines.append(f"  - {w['name']} ({w['category']}) — {w['distance_km']} km away [{w['lat']}, {w['lon']}]. Notes: {w['notes'] or 'None'}")
            if analysis["nearby_field_notes"]:
                geo_lines.append("Personal Field Notebook Entries Nearby:")
                for n in analysis["nearby_field_notes"][:5]:
                    geo_lines.append(f"  - {n['location_name']} ({n['distance_km']} km, {n['created_at'][:10]}): {n['observation']}")

            idx = len(sources) + 1
            context_blocks.append(f"[{idx}] (Verified Local Map Intelligence — map_store.db)\n" + "\n".join(geo_lines))
            sources.append({"file": "Map Intelligence (SQLite)", "page": 1, "score": 0.96})
        except Exception:
            pass

    # 6. Saved Offline Research Pages
    if task in ("chat", "survival", "research") and not intent["is_greeting"]:
        try:
            import research
            saved_hits = research.search_offline_research(message)
            for sh in saved_hits[:2]:
                if float(sh.get("score", 0)) >= 0.34:
                    idx = len(sources) + 1
                    context_blocks.append(
                        f"[{idx}] (Offline Saved Research: {sh.get('title', 'Untitled')})\n{sh.get('snippet', '')}"
                    )
                    sources.append({
                        "file": f"Research: {sh.get('title', 'Saved Page')}",
                        "page": 1,
                        "score": sh["score"],
                    })
        except Exception:
            pass

    return {
        "intent": intent,
        "context_blocks": context_blocks,
        "sources": sources,
        "extra_system_context": "\n\n".join(system_notes),
    }
