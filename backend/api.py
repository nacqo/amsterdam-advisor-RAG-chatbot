"""FastAPI surface for the Amsterdam advisor.

Endpoints:
  GET  /health      - liveness + KB/voice status
  POST /chat        - grounded chat answer (+ sources, tools used)
  POST /transcribe  - audio -> text (Whisper)
  POST /speak       - text -> audio (TTS)
  POST /upload      - add a PDF/MD to the knowledge base and re-index

The agent and voice service are built lazily on first use so the process starts
fast and an absent voice key doesn't block text chat.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

from agent import AmsterdamAdvisor
from config import get_settings
from transcription import VoiceService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("amsterdam_advisor.api")

settings = get_settings()
app = FastAPI(title="Amsterdam Advisor API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

_advisor: AmsterdamAdvisor | None = None
_voice: VoiceService | None = None


def get_advisor() -> AmsterdamAdvisor:
    global _advisor
    if _advisor is None:
        _advisor = AmsterdamAdvisor(settings)
    return _advisor


def get_voice() -> VoiceService:
    global _voice
    if _voice is None:
        _voice = VoiceService(settings)
    return _voice


# --- request/response models ----------------------------------------------
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    thread_id: str = Field(default="default", min_length=1, max_length=128)


class Source(BaseModel):
    content: str
    source: str
    topic: str


class ChatResponse(BaseModel):
    message: str
    sources: list[Source]
    tools_used: list[str]
    thread_id: str
    success: bool


class SpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)


# --- endpoints -------------------------------------------------------------
@app.on_event("shutdown")
def _shutdown() -> None:
    """Release the Postgres connection pool (no-op for MemorySaver)."""
    from memory import close_checkpointer

    close_checkpointer()


@app.get("/health")
def health() -> dict:
    """Report liveness, indexed chunk count, and whether voice is configured."""
    try:
        count = get_advisor().retriever.count()
        kb_ready = count > 0
    except Exception as exc:
        logger.warning("Health: retriever not ready: %s", exc)
        count, kb_ready = 0, False
    return {
        "status": "ok",
        "kb_ready": kb_ready,
        "kb_chunks": count,
        "voice_enabled": settings.voice_enabled,
    }


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    """Answer a grounded question. Validation handled by the request model."""
    result = get_advisor().chat(req.message, thread_id=req.thread_id)
    return ChatResponse(**result)


@app.post("/transcribe")
async def transcribe(file: UploadFile = File(...)) -> dict:
    """Transcribe an uploaded audio clip to text via Whisper."""
    voice = get_voice()
    if not voice.enabled:
        raise HTTPException(503, "Voice is not configured (set OPENAI_API_KEY).")
    audio = await file.read()
    try:
        text = voice.transcribe(audio, filename=file.filename or "audio.webm")
    except Exception as exc:
        logger.exception("Transcription failed")
        raise HTTPException(502, f"Transcription failed: {exc}")
    return {"text": text}


@app.post("/speak")
def speak(req: SpeakRequest) -> Response:
    """Synthesise speech (MP3) from text via OpenAI TTS."""
    voice = get_voice()
    if not voice.enabled:
        raise HTTPException(503, "Voice is not configured (set OPENAI_API_KEY).")
    try:
        audio = voice.synthesize(req.text)
    except Exception as exc:
        logger.exception("Speech synthesis failed")
        raise HTTPException(502, f"Speech synthesis failed: {exc}")
    return Response(content=audio, media_type="audio/mpeg")


@app.post("/upload")
async def upload(file: UploadFile = File(...), reindex: bool = Form(True)) -> dict:
    """Add a PDF/Markdown file to the knowledge base, optionally re-indexing.

    The file is saved into the data directory; if reindex is true the whole vector
    store is rebuilt so the new content is immediately searchable.
    """
    name = file.filename or ""
    if not name.lower().endswith((".pdf", ".md")):
        raise HTTPException(400, "Only .pdf and .md files are accepted.")
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB limit.")

    dest = settings.data_dir / name
    dest.write_bytes(data)
    logger.info("Saved upload to %s (%d bytes)", dest, len(data))

    chunks = None
    if reindex:
        from ingest import index_file  # imported lazily; heavy import

        global _advisor
        try:
            # Append just this file to the live collection (no destructive rebuild,
            # so it can't pull the DB out from under the running server's handle).
            chunks = index_file(dest)
            _advisor = None  # force rebuild so the new chunks are served
        except Exception as exc:
            logger.exception("Re-index after upload failed")
            raise HTTPException(500, f"Saved file but re-indexing failed: {exc}")
    return {"saved": name, "reindexed": reindex, "kb_chunks": chunks}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api:app", host=settings.api_host, port=settings.api_port, reload=False)
