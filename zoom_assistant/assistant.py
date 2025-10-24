"""High-level orchestration layer for Zoom meeting assistant operations."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

from .config import load_email_config, load_zoom_config
from .email_sender import EmailSender
from .note_manager import NoteManager
from .zoom_api import ZoomClient


@dataclass
class MeetingDetails:
    meeting_id: str
    join_url: str
    start_url: str
    topic: str
    password: Optional[str]
    invites_sent: bool = False


class ZoomAssistant:
    """Facade exposing the assistant capabilities."""

    def __init__(
        self,
        *,
        tenant_slug: str = "default",
        tenant_name: Optional[str] = None,
        note_manager: Optional[NoteManager] = None,
    ) -> None:
        zoom_config = load_zoom_config()
        email_config = load_email_config(required=False)

        self._zoom_client = ZoomClient(zoom_config)
        self._email_sender = EmailSender(email_config) if email_config else None
        self._tenant_slug = tenant_slug
        self._note_manager = note_manager or NoteManager(
            default_tenant_slug=tenant_slug,
            default_tenant_name=tenant_name,
        )

    def schedule_meeting(
        self,
        topic: str,
        start_time_iso: str,
        duration_minutes: int,
        agenda: Optional[str] = None,
        invitees: Optional[Iterable[str]] = None,
    ) -> MeetingDetails:
        payload = self._zoom_client.create_meeting(
            topic=topic,
            start_time=start_time_iso,
            duration_minutes=duration_minutes,
            agenda=agenda,
        )
        details = MeetingDetails(
            meeting_id=str(payload["id"]),
            join_url=payload["join_url"],
            start_url=payload["start_url"],
            topic=payload.get("topic", topic),
            password=payload.get("password"),
        )
        start_raw = payload.get("start_time") or start_time_iso
        start_dt = _parse_iso_datetime(start_raw)
        self._note_manager.record_meeting(
            details.meeting_id,
            tenant_slug=self._tenant_slug,
            topic=details.topic,
            start_time=start_dt,
        )

        if invitees and self._email_sender:
            subject = f"Zoom Meeting Invite: {details.topic}"
            body = self._build_invite_body(details, agenda)
            self._email_sender.send_invite(subject, body, invitees)
            details.invites_sent = True

        return details

    def _build_invite_body(self, details: MeetingDetails, agenda: Optional[str]) -> str:
        lines = [
            f"You are invited to the Zoom meeting '{details.topic}'.",
            f"Join link: {details.join_url}",
        ]
        if details.password:
            lines.append(f"Passcode: {details.password}")
        if agenda:
            lines.append("")
            lines.append("Agenda:")
            lines.append(agenda)
        return "\n".join(lines)

    def add_note(self, meeting_id: str, text: str, author: str = "assistant") -> None:
        self._note_manager.append_note(
            meeting_id,
            text,
            tenant_slug=self._tenant_slug,
            author=author,
        )

    def ingest_transcript(self, meeting_id: str, transcript_path: Path, author: str = "transcript") -> None:
        self._note_manager.ingest_transcript_file(
            meeting_id,
            transcript_path,
            tenant_slug=self._tenant_slug,
            author=author,
        )

    def export_notes(self, meeting_id: str):
        return self._note_manager.export_notes(meeting_id, tenant_slug=self._tenant_slug)

    def summarize_meeting(self, meeting_id: str, sentence_count: int = 5) -> str:
        self._note_manager.record_meeting(meeting_id, tenant_slug=self._tenant_slug)
        return self._note_manager.summarize(
            meeting_id,
            tenant_slug=self._tenant_slug,
            sentence_count=sentence_count,
        )

    def get_summary(self, meeting_id: str) -> str:
        return self._note_manager.fetch_summary(meeting_id, tenant_slug=self._tenant_slug)

    def list_meetings(self, page_size: int = 5):
        return self._zoom_client.list_meetings(page_size=page_size)

    @property
    def can_send_email(self) -> bool:
        return self._email_sender is not None

    @property
    def note_manager(self) -> NoteManager:
        return self._note_manager

    @property
    def tenant_slug(self) -> str:
        return self._tenant_slug


def _parse_iso_datetime(raw: str) -> Optional[datetime]:
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        return datetime.fromisoformat(raw)
    except ValueError:
        return None
