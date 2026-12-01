"""security_routes.py - FastAPI endpoints for Security & Privacy Center."""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional

import security

router = APIRouter(prefix="/api/security", tags=["security"])

class PinRequest(BaseModel):
    pin: str

class WipeRequest(BaseModel):
    scope: str = "all"  # 'all' | 'conversations' | 'uploads' | 'index' | 'memory'

@router.get("/status")
def security_status():
    return security.get_security_status()

@router.get("/audit")
def audit_logs(limit: int = Query(50, ge=1, le=500)):
    return {"logs": security.get_audit_logs(limit=limit)}

@router.post("/lock/set")
def set_pin(req: PinRequest):
    ok = security.set_lock_pin(req.pin)
    if not ok:
        raise HTTPException(status_code=400, detail="PIN must be at least 4 digits")
    return {"ok": True, "message": "Session lock enabled"}

@router.post("/lock/verify")
def verify_pin(req: PinRequest):
    valid = security.verify_lock_pin(req.pin)
    return {"valid": valid}

@router.post("/lock/remove")
def remove_pin(req: PinRequest):
    ok = security.remove_lock_pin(req.pin)
    if not ok:
        raise HTTPException(status_code=403, detail="Invalid PIN")
    return {"ok": True, "message": "Session lock disabled"}

@router.post("/wipe")
def wipe_user_data(req: WipeRequest):
    res = security.wipe_data(req.scope)
    return res
