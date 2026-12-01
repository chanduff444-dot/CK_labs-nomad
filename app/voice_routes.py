"""voice_routes.py - FastAPI endpoints for offline voice interaction."""
import os
import shutil
import tempfile
from pathlib import Path
from fastapi import APIRouter, File, UploadFile, HTTPException, Form
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional

import voice
from llm import generate_response

router = APIRouter(prefix="/api/voice", tags=["voice"])

class SpeakRequest(BaseModel):
    text: str
    language: Optional[str] = "en"

class VoiceDialogueRequest(BaseModel):
    text: str
    language: Optional[str] = "en"
    model: Optional[str] = None
    target_lang: Optional[str] = "Tamil"

@router.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    language: Optional[str] = Form("auto")
):
    suffix = Path(file.filename).suffix or ".wav"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name

    try:
        res = voice.transcribe_audio_file(tmp_path, language=language)
        return res
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)

@router.post("/speak")
def speak_text(req: SpeakRequest):
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Empty text")
    lang = req.language or "en"
    audio_url = voice.text_to_speech(req.text, language=lang)
    if not audio_url:
        return JSONResponse(status_code=500, content={"error": "TTS synthesis failed", "audio_url": "", "voice_matched": False})
    matched = audio_url.endswith(".mp3") or voice.has_offline_voice(lang)
    return {"ok": True, "audio_url": audio_url, "voice_matched": matched}

@router.get("/audio/{filename}")
def get_audio_file(filename: str):
    file_path = voice.AUDIO_DIR / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Audio file not found")
    media = "audio/mpeg" if filename.lower().endswith(".mp3") else "audio/wav"
    return FileResponse(str(file_path), media_type=media)

@router.post("/dialogue")
async def voice_dialogue_pipeline(
    file: UploadFile = File(...),
    language: Optional[str] = Form("auto"),
    model: Optional[str] = Form(None)
):
    """
    End-to-End Voice Conversation Mode:
    User speaks -> Faster-Whisper Speech recognition -> Local LLM -> Response generation -> Voice TTS output.
    """
    suffix = Path(file.filename).suffix or ".wav"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name

    try:
        # 1. Speech-to-text
        stt_result = voice.transcribe_audio_file(tmp_path, language=language)
        user_text = stt_result.get("text", "").strip()
        detected_lang = stt_result.get("language", "en")
        
        if not user_text:
            return {
                "ok": False,
                "error": "No speech detected in audio.",
                "transcript": "",
                "reply": "",
                "audio_url": ""
            }

        # 2. Local LLM generation
        chunks = []
        for chunk in generate_response(
            message=user_text,
            history=[],
            task="chat",
            model=model,
            target_lang="Tamil" if detected_lang == "ta" else "English"
        ):
            chunks.append(chunk)
        reply_text = "".join(chunks).strip()

        # 3. Text-to-speech
        audio_url = voice.text_to_speech(reply_text[:500], language=detected_lang)

        return {
            "ok": True,
            "transcript": user_text,
            "detected_language": detected_lang,
            "reply": reply_text,
            "audio_url": audio_url
        }
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
