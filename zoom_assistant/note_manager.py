"""Utilities for capturing notes and producing meeting summaries."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from .database import Database, init_database, new_id, utc_now_iso


def _default_tenant_name(slug: str) -> str:
    return slug.replace("-", " ").title() or "Default"


def _serialize_datetime(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if value.tzinfo:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value.replace(microsecond=0).isoformat() + "Z"


@dataclass
class NoteManager:
    """Persist notes/summaries in a multi-tenant SQLite database."""

    database: Database = field(default_factory=Database)
    default_tenant_slug: str = "default"
    default_tenant_name: Optional[str] = None

    def __post_init__(self) -> None:
        init_database(self.database.path if hasattr(self.database, "path") else None)
        with self.database.session() as conn:
            self._ensure_tenant(conn, self.default_tenant_slug, self.default_tenant_name)

    def _ensure_tenant(self, conn, slug: str, name: Optional[str] = None) -> str:
        row = conn.execute("SELECT id FROM tenants WHERE slug = ?", (slug,)).fetchone()
        if row:
            return row["id"]
        tenant_id = new_id()
        conn.execute(
            "INSERT INTO tenants (id, slug, name, created_at) VALUES (?, ?, ?, ?)",
            (tenant_id, slug, name or _default_tenant_name(slug), utc_now_iso()),
        )
        return tenant_id

    def _get_tenant(self, conn, slug: str) -> Optional[str]:
        row = conn.execute("SELECT id FROM tenants WHERE slug = ?", (slug,)).fetchone()
        return row["id"] if row else None

    def _get_or_create_meeting(
        self,
        conn,
        tenant_id: str,
        meeting_id: str,
        *,
        topic: Optional[str] = None,
        start_time: Optional[datetime] = None,
    ) -> str:
        row = conn.execute(
            "SELECT id, topic, start_time FROM meetings WHERE tenant_id = ? AND zoom_meeting_id = ?",
            (tenant_id, meeting_id),
        ).fetchone()
        serialized_start = _serialize_datetime(start_time)
        if row:
            updates = []
            params: List[str] = []
            if topic and row["topic"] != topic:
                updates.append("topic = ?")
                params.append(topic)
            if serialized_start and row["start_time"] != serialized_start:
                updates.append("start_time = ?")
                params.append(serialized_start)
            if updates:
                updates.append("updated_at = ?")
                params.append(utc_now_iso())
                params.extend([tenant_id, meeting_id])
                conn.execute(
                    f"UPDATE meetings SET {', '.join(updates)} WHERE tenant_id = ? AND zoom_meeting_id = ?",
                    params,
                )
            return row["id"]
        meeting_row_id = new_id()
        conn.execute(
            """
            INSERT INTO meetings (id, tenant_id, zoom_meeting_id, topic, start_time, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                meeting_row_id,
                tenant_id,
                meeting_id,
                topic or meeting_id,
                serialized_start,
                utc_now_iso(),
                utc_now_iso(),
            ),
        )
        return meeting_row_id

    def record_meeting(
        self,
        meeting_id: str,
        *,
        tenant_slug: Optional[str] = None,
        topic: Optional[str] = None,
        start_time: Optional[datetime] = None,
    ) -> None:
        slug = tenant_slug or self.default_tenant_slug
        with self.database.session() as conn:
            tenant_id = self._ensure_tenant(conn, slug)
            self._get_or_create_meeting(
                conn,
                tenant_id,
                meeting_id,
                topic=topic,
                start_time=start_time,
            )

    def append_note(
        self,
        meeting_id: str,
        text: str,
        *,
        tenant_slug: Optional[str] = None,
        author: str = "assistant",
        source: str = "manual",
        meeting_topic: Optional[str] = None,
        meeting_start: Optional[datetime] = None,
    ) -> None:
        slug = tenant_slug or self.default_tenant_slug
        text = text.strip()
        if not text:
            return
        with self.database.session() as conn:
            tenant_id = self._ensure_tenant(conn, slug)
            meeting_row_id = self._get_or_create_meeting(
                conn,
                tenant_id,
                meeting_id,
                topic=meeting_topic,
                start_time=meeting_start,
            )
            conn.execute(
                """
                INSERT INTO notes (id, meeting_id, author, source, text, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id(),
                    meeting_row_id,
                    author.strip() or "assistant",
                    source,
                    text,
                    utc_now_iso(),
                ),
            )

    def export_notes(self, meeting_id: str, *, tenant_slug: Optional[str] = None) -> List[Dict[str, str]]:
        slug = tenant_slug or self.default_tenant_slug
        with self.database.session() as conn:
            tenant_id = self._get_tenant(conn, slug)
            if not tenant_id:
                return []
            meeting_row = conn.execute(
                "SELECT id FROM meetings WHERE tenant_id = ? AND zoom_meeting_id = ?",
                (tenant_id, meeting_id),
            ).fetchone()
            if not meeting_row:
                return []
            rows = conn.execute(
                "SELECT author, source, text, created_at FROM notes WHERE meeting_id = ? ORDER BY created_at ASC",
                (meeting_row["id"],),
            ).fetchall()
            return [
                {
                    "timestamp": row["created_at"],
                    "author": row["author"],
                    "source": row["source"],
                    "text": row["text"],
                }
                for row in rows
            ]

    def list_meeting_ids(self, *, tenant_slug: Optional[str] = None) -> List[str]:
        slug = tenant_slug or self.default_tenant_slug
        with self.database.session() as conn:
            tenant_id = self._get_tenant(conn, slug)
            if not tenant_id:
                return []
            rows = conn.execute(
                "SELECT zoom_meeting_id FROM meetings WHERE tenant_id = ? ORDER BY created_at DESC",
                (tenant_id,),
            ).fetchall()
            return [row["zoom_meeting_id"] for row in rows]

    def ingest_transcript_file(
        self,
        meeting_id: str,
        transcript_path: Path,
        *,
        tenant_slug: Optional[str] = None,
        author: str = "transcript",
    ) -> None:
        text = transcript_path.read_text(encoding="utf-8")
        segments = [segment.strip() for segment in text.splitlines() if segment.strip()]
        for segment in segments:
            self.append_note(
                meeting_id,
                segment,
                tenant_slug=tenant_slug,
                author=author,
                source="transcript",
            )

    def summarize(self, meeting_id: str, *, tenant_slug: Optional[str] = None, sentence_count: int = 5) -> str:
        notes = self.export_notes(meeting_id, tenant_slug=tenant_slug)
        if not notes:
            return ""
        summary_text = _build_structured_summary(
            (note["text"] for note in notes if note.get("text")),
            max_items=sentence_count,
        )
        if not summary_text:
            return ""
        slug = tenant_slug or self.default_tenant_slug
        with self.database.session() as conn:
            tenant_id = self._get_tenant(conn, slug)
            if not tenant_id:
                return summary_text
            meeting_row = conn.execute(
                "SELECT id FROM meetings WHERE tenant_id = ? AND zoom_meeting_id = ?",
                (tenant_id, meeting_id),
            ).fetchone()
            if not meeting_row:
                return summary_text
            existing = conn.execute(
                "SELECT id FROM summaries WHERE meeting_id = ?",
                (meeting_row["id"],),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE summaries SET content = ?, generated_at = ? WHERE id = ?",
                    (summary_text, utc_now_iso(), existing["id"]),
                )
            else:
                conn.execute(
                    "INSERT INTO summaries (id, meeting_id, content, generated_at) VALUES (?, ?, ?, ?)",
                    (new_id(), meeting_row["id"], summary_text, utc_now_iso()),
                )
        return summary_text

    def fetch_summary(self, meeting_id: str, *, tenant_slug: Optional[str] = None) -> str:
        slug = tenant_slug or self.default_tenant_slug
        with self.database.session() as conn:
            tenant_id = self._get_tenant(conn, slug)
            if not tenant_id:
                return ""
            meeting_row = conn.execute(
                "SELECT id FROM meetings WHERE tenant_id = ? AND zoom_meeting_id = ?",
                (tenant_id, meeting_id),
            ).fetchone()
            if not meeting_row:
                return ""
            row = conn.execute(
                "SELECT content FROM summaries WHERE meeting_id = ?",
                (meeting_row["id"],),
            ).fetchone()
            return row["content"] if row else ""

    def has_summary(self, meeting_id: str, *, tenant_slug: Optional[str] = None) -> bool:
        return bool(self.fetch_summary(meeting_id, tenant_slug=tenant_slug))



_BASIC_FIELDS = {
    "date": "Date",
    "time": "Time",
    "location": "Location",
}

_SECTION_ALIASES: Dict[str, str] = {
    "basic information": "Basic Information",
    "basic info": "Basic Information",
    "attendees": "Attendees",
    "parent-child relationship": "Parent-Child Relationship",
    "parent child relationship": "Parent-Child Relationship",
    "parent-child": "Parent-Child Relationship",
    "activities": "Activities",
    "communication": "Communication",
    "fulfillment of needs": "Fulfillment of Needs",
    "needs": "Fulfillment of Needs",
    "physical needs": "Physical Needs",
    "emotional needs": "Emotional Needs",
    "interventions": "Interventions",
    "compliance": "Compliance",
    "factual": "Factual Notes",
    "observations": "Factual Notes",
}

_SUMMARY_SECTION_ORDER: List[Tuple[str, List[str]]] = [
    ("Basic Information", []),
    ("Attendees", []),
    ("Observations of Interaction", ["Parent-Child Relationship", "Activities", "Communication"]),
    ("Fulfillment of Needs", ["Physical Needs", "Emotional Needs"]),
    ("Interventions", []),
    ("Compliance", []),
    ("Factual Notes", []),
]


def _build_structured_summary(text_entries: Iterable[str], max_items: int = 5) -> str:
    basic_info: Dict[str, List[str]] = {field: [] for field in _BASIC_FIELDS.values()}
    sections: Dict[str, List[str]] = defaultdict(list)
    for entry in text_entries:
        if not entry:
            continue
        label, detail = _split_label_detail(entry)
        if label:
            normalized = label.lower()
            if normalized in _BASIC_FIELDS:
                basic_field = _BASIC_FIELDS[normalized]
                basic_info[basic_field].append(detail)
                continue
            if normalized in _SECTION_ALIASES:
                section = _SECTION_ALIASES[normalized]
                if section == "Basic Information":
                    if _ingest_basic_info_detail(detail, basic_info):
                        continue
                    sections["Factual Notes"].append(detail)
                    continue
                sections[section].append(detail)
                continue
        sections["Factual Notes"].append(entry.strip())

    lines: List[str] = []
    for title, subsections in _SUMMARY_SECTION_ORDER:
        if title == "Basic Information":
            lines.append("Basic Information:")
            for key in (_BASIC_FIELDS["date"], _BASIC_FIELDS["time"], _BASIC_FIELDS["location"]):
                values = basic_info[key]
                if values:
                    lines.append(f"- {key}: {'; '.join(values)}")
                else:
                    lines.append(f"- {key}: Not recorded.")
            continue

        if title == "Observations of Interaction":
            lines.append("Observations of Interaction:")
            for subsection in subsections:
                lines.append(f"{subsection}:")
                items = sections.get(subsection, [])
                for item in items[:max_items]:
                    lines.append(f"- {item}")
                if not items:
                    lines.append("- Not recorded.")
            continue

        if title == "Fulfillment of Needs":
            lines.append("Fulfillment of Needs:")
            for subsection in subsections:
                lines.append(f"{subsection}:")
                items = sections.get(subsection, [])
                for item in items[:max_items]:
                    lines.append(f"- {item}")
                if not items:
                    lines.append("- Not recorded.")
            if sections.get("Fulfillment of Needs"):
                for item in sections["Fulfillment of Needs"][:max_items]:
                    lines.append(f"- {item}")
            continue

        lines.append(f"{title}:")
        entries = sections.get(title, [])
        if not entries:
            lines.append("- Not recorded.")
        else:
            for item in entries[:max_items]:
                lines.append(f"- {item}")
    return "\n".join(lines).strip()


def _split_label_detail(entry: str) -> Tuple[str, str]:
    match = re.match(r"\s*([A-Za-z][A-Za-z\s\/-]+):\s*(.+)", entry)
    if not match:
        return "", entry.strip()
    label = match.group(1).strip()
    detail = match.group(2).strip()
    return label, detail


def _ingest_basic_info_detail(detail: str, store: Dict[str, List[str]]) -> bool:
    """Try to pull date/time/location fields out of a free-form detail string."""
    found = False
    for chunk in re.split(r"[;,]", detail):
        chunk = chunk.strip()
        if not chunk:
            continue
        match = re.match(r"(date|time|location)\s*[:\-]\s*(.+)", chunk, flags=re.IGNORECASE)
        if not match:
            continue
        field = match.group(1).lower()
        value = match.group(2).strip()
        if value:
            store[_BASIC_FIELDS[field]].append(value)
            found = True
    return found
