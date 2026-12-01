"""research_routes.py - FastAPI endpoints for Offline Research & Online Browsing."""
from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel
from typing import Optional, List

import research

router = APIRouter(prefix="/api/research", tags=["research"])

class SavePageRequest(BaseModel):
    title: str
    content: str
    url: Optional[str] = ""
    tags: Optional[List[str]] = None

@router.get("/status")
def research_status():
    online = research.is_online()
    return {
        "online_available": online,
        "mode_recommended": "online" if online else "offline"
    }

@router.get("/pages")
def list_pages():
    return {"pages": research.list_saved_pages()}

@router.post("/pages")
def save_page(req: SavePageRequest):
    entry = research.save_page(req.title, req.content, req.url, req.tags)
    return {"ok": True, "page": entry}

@router.get("/search/offline")
def search_offline(q: str = Query(..., min_length=1)):
    results = research.search_offline_research(q)
    return {"query": q, "mode": "offline", "results": results}

@router.get("/search/online")
def search_online(q: str = Query(..., min_length=1)):
    res = research.live_online_search(q)
    return res
