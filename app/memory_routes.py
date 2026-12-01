"""memory_routes.py - FastAPI endpoints for memory management in Chandu AI Lab."""
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
import memory

router = APIRouter(prefix="/api/memory", tags=["memory"])

class MessageModel(BaseModel):
    role: str
    content: str
    timestamp: Optional[str] = None

class ConversationSaveRequest(BaseModel):
    id: Optional[str] = None
    title: Optional[str] = None
    messages: List[dict]
    password: Optional[str] = None

class FactCreateRequest(BaseModel):
    fact: str
    source_conversation_id: Optional[str] = None
    tags: Optional[List[str]] = None

class ProjectSaveRequest(BaseModel):
    name: str
    notes: Optional[List[str]] = None
    decisions: Optional[List[str]] = None
    context: Optional[str] = None

class ImportRequest(BaseModel):
    archive: dict
    password: Optional[str] = None
    merge: bool = True

# --- Conversations ---
@router.get("/conversations")
def list_conversations():
    return {"conversations": memory.list_conversations()}

@router.get("/conversations/{cid}")
def get_conversation(cid: str, password: Optional[str] = Query(None)):
    conv = memory.get_conversation(cid, password=password)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if conv.get("encrypted") and conv.get("error"):
        raise HTTPException(status_code=401, detail=conv["error"])
    return conv

@router.post("/conversations")
def save_conversation(req: ConversationSaveRequest):
    saved = memory.save_conversation(
        messages=req.messages,
        cid=req.id,
        title=req.title,
        password=req.password
    )
    return {"ok": True, "conversation": saved}

@router.delete("/conversations/{cid}")
def delete_conversation(cid: str):
    success = memory.delete_conversation(cid)
    if not success:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"ok": True, "id": cid}

# --- Long-Term Facts ---
@router.get("/facts")
def list_facts():
    return {"facts": memory.list_facts()}

@router.post("/facts")
def add_fact(req: FactCreateRequest):
    fact = memory.add_fact(
        fact=req.fact,
        source_conversation_id=req.source_conversation_id,
        tags=req.tags
    )
    return {"ok": True, "fact": fact}

@router.delete("/facts/{fid}")
def delete_fact(fid: str):
    success = memory.delete_fact(fid)
    if not success:
        raise HTTPException(status_code=404, detail="Fact not found")
    return {"ok": True, "id": fid}

# --- Project Memory ---
@router.get("/projects")
def list_projects():
    return {"projects": memory.list_projects()}

@router.get("/projects/{name}")
def get_project(name: str):
    proj = memory.get_project(name)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return proj

@router.post("/projects")
def save_project(req: ProjectSaveRequest):
    proj = memory.save_project(
        name=req.name,
        notes=req.notes,
        decisions=req.decisions,
        context=req.context
    )
    return {"ok": True, "project": proj}

@router.delete("/projects/{name}")
def delete_project(name: str):
    success = memory.delete_project(name)
    if not success:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"ok": True, "name": name}

# --- Unified Search ---
@router.get("/search")
def search_memory(q: str = Query(..., min_length=1), top_k: int = Query(20, ge=1, le=100)):
    return memory.search_all(q, top_k=top_k)

# --- Export / Import ---
@router.get("/export")
def export_memory(password: Optional[str] = Query(None)):
    return memory.export_all(password=password)

@router.post("/import")
def import_memory(req: ImportRequest):
    res = memory.import_all(req.archive, password=req.password, merge=req.merge)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Import failed"))
    return res
