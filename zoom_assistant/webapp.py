"""FastAPI web interface for the Zoom meeting assistant."""

from __future__ import annotations

import secrets
import tempfile
from pathlib import Path
from typing import Dict, List
from urllib.parse import quote

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates

from . import ZoomAssistant
from .config import load_web_auth_config

app = FastAPI(title="Zoom Meeting Assistant")

web_auth = load_web_auth_config()
assistant = ZoomAssistant(tenant_slug=web_auth.tenant_slug if web_auth else "default")
note_manager = assistant.note_manager
security = HTTPBasic()

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def _redirect_with_message(message: str) -> RedirectResponse:
    encoded = quote(message)
    return RedirectResponse(url=f"/?message={encoded}", status_code=303)


def require_basic_auth(credentials: HTTPBasicCredentials = Depends(security)) -> str:
    assert web_auth is not None  # For type checkers; load_web_auth_config enforces presence.
    username_ok = secrets.compare_digest(credentials.username, web_auth.username)
    password_ok = secrets.compare_digest(credentials.password, web_auth.password)
    if not (username_ok and password_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials.",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


def _list_meetings_with_summary_flag() -> List[Dict[str, object]]:
    meetings: List[Dict[str, object]] = []
    for meeting_id in note_manager.list_meeting_ids(tenant_slug=assistant.tenant_slug):
        meetings.append(
            {
                "meeting_id": meeting_id,
                "has_summary": note_manager.has_summary(meeting_id, tenant_slug=assistant.tenant_slug),
                "note_count": len(assistant.export_notes(meeting_id)),
            }
        )
    return meetings


@app.get("/", response_class=HTMLResponse, dependencies=[Depends(require_basic_auth)])
async def index(request: Request, message: str | None = None) -> HTMLResponse:
    meetings = _list_meetings_with_summary_flag()
    context = {
        "request": request,
        "meetings": meetings,
        "message": message,
    }
    return templates.TemplateResponse("index.html", context)


@app.post("/notes", dependencies=[Depends(require_basic_auth)])
async def add_note(
    meeting_id: str = Form(...),
    text: str = Form(...),
    author: str = Form("assistant"),
) -> RedirectResponse:
    text = text.strip()
    if not meeting_id.strip() or not text:
        return _redirect_with_message("Meeting ID and note text are required.")
    assistant.add_note(meeting_id.strip(), text, author=author.strip() or "assistant")
    return _redirect_with_message("Note added successfully.")


@app.post("/transcripts", dependencies=[Depends(require_basic_auth)])
async def ingest_transcript(
    meeting_id: str = Form(...),
    transcript: UploadFile = File(...),
) -> RedirectResponse:
    meeting_id = meeting_id.strip()
    if not meeting_id:
        return _redirect_with_message("Meeting ID is required for transcript ingest.")
    contents = await transcript.read()
    if not contents.strip():
        return _redirect_with_message("Transcript file was empty.")
    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        tmp.write(contents)
        temp_path = Path(tmp.name)
    try:
        assistant.ingest_transcript(meeting_id, temp_path)
    finally:
        try:
            temp_path.unlink()
        except FileNotFoundError:
            pass
    return _redirect_with_message("Transcript ingested successfully.")


@app.post("/summaries", dependencies=[Depends(require_basic_auth)])
async def generate_summary(
    meeting_id: str = Form(...),
    sentences: int = Form(5),
) -> RedirectResponse:
    meeting_id = meeting_id.strip()
    if not meeting_id:
        return _redirect_with_message("Meeting ID is required to generate a summary.")
    sentences = max(1, sentences)
    summary = assistant.summarize_meeting(meeting_id, sentence_count=sentences)
    if not summary:
        return _redirect_with_message("No notes found for that meeting.")
    return RedirectResponse(url=f"/summary/{meeting_id}", status_code=303)


@app.get("/summary/{meeting_id}", response_class=HTMLResponse, dependencies=[Depends(require_basic_auth)])
async def view_summary(meeting_id: str, request: Request) -> HTMLResponse:
    summary = assistant.get_summary(meeting_id)
    if not summary:
        summary = assistant.summarize_meeting(meeting_id)
        if not summary:
            raise HTTPException(status_code=404, detail="No notes recorded for this meeting.")
    context = {
        "request": request,
        "meeting_id": meeting_id,
        "summary": summary,
    }
    return templates.TemplateResponse("summary.html", context)


@app.get("/meetings/{meeting_id}", response_class=HTMLResponse, dependencies=[Depends(require_basic_auth)])
async def view_meeting(meeting_id: str, request: Request) -> HTMLResponse:
    notes = assistant.export_notes(meeting_id)
    context = {
        "request": request,
        "meeting_id": meeting_id,
        "notes": notes,
        "has_notes": bool(notes),
        "summary_available": note_manager.has_summary(meeting_id, tenant_slug=assistant.tenant_slug),
    }
    return templates.TemplateResponse("meeting.html", context)
