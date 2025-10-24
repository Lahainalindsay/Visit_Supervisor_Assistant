"""Command line interface for the Zoom meeting assistant."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import List

from zoom_assistant import ZoomAssistant


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Zoom meeting assistant CLI")
    parser.add_argument("--tenant", default="default", help="Tenant slug to scope operations")
    subparsers = parser.add_subparsers(dest="command", required=True)

    schedule_parser = subparsers.add_parser("schedule", help="Create a Zoom meeting and optionally send invites")
    schedule_parser.add_argument("--topic", required=True, help="Meeting topic/title")
    schedule_parser.add_argument(
        "--start",
        required=True,
        help="Meeting start time in ISO 8601 format (e.g. 2024-07-15T15:00:00Z)",
    )
    schedule_parser.add_argument("--duration", required=True, type=int, help="Meeting duration in minutes")
    schedule_parser.add_argument("--agenda", help="Optional meeting agenda text")
    schedule_parser.add_argument(
        "--invite",
        nargs="+",
        help="Email addresses to receive the meeting invite (requires SMTP configuration)",
    )

    note_parser = subparsers.add_parser("note", help="Append a note to an existing meeting")
    note_parser.add_argument("--meeting-id", required=True, help="Zoom meeting ID")
    note_parser.add_argument("--text", help="Text of the note to append")
    note_parser.add_argument("--author", default="assistant", help="Author of the note")
    note_parser.add_argument(
        "--transcript",
        type=Path,
        help="Path to a transcript file to ingest (each line treated as a note)",
    )

    summary_parser = subparsers.add_parser("summarize", help="Create a summary from stored meeting notes")
    summary_parser.add_argument("--meeting-id", required=True, help="Zoom meeting ID")
    summary_parser.add_argument("--sentences", type=int, default=5, help="Number of sentences in the summary")

    list_parser = subparsers.add_parser("list", help="List meetings from Zoom")
    list_parser.add_argument("--page-size", type=int, default=5, help="Number of meetings to request")

    return parser.parse_args()


def _handle_schedule(assistant: ZoomAssistant, args: argparse.Namespace) -> None:
    invitees: List[str] = args.invite or []
    details = assistant.schedule_meeting(
        topic=args.topic,
        start_time_iso=args.start,
        duration_minutes=args.duration,
        agenda=args.agenda,
        invitees=invitees,
    )
    print("Meeting created:")
    print(f"  Topic: {details.topic}")
    print(f"  Meeting ID: {details.meeting_id}")
    print(f"  Join URL: {details.join_url}")
    print(f"  Start URL: {details.start_url}")
    if details.password:
        print(f"  Passcode: {details.password}")
    if invitees and details.invites_sent:
        print(f"  Invites sent to: {', '.join(invitees)}")
    elif invitees and not assistant.can_send_email:
        print("  (Email configuration missing; invites were not sent.)")


def _handle_note(assistant: ZoomAssistant, args: argparse.Namespace) -> None:
    if args.transcript:
        assistant.ingest_transcript(args.meeting_id, args.transcript)
        print(f"Ingested transcript from {args.transcript}")
    elif args.text:
        assistant.add_note(args.meeting_id, args.text, author=args.author)
        print("Note added.")
    else:
        raise SystemExit("Either --text or --transcript must be provided for note command.")


def _handle_summarize(assistant: ZoomAssistant, args: argparse.Namespace) -> None:
    summary = assistant.summarize_meeting(args.meeting_id, sentence_count=args.sentences)
    if not summary:
        print("No notes available to summarize.")
        return
    print("Summary:")
    print(summary)


def _handle_list(assistant: ZoomAssistant, args: argparse.Namespace) -> None:
    meetings = assistant.list_meetings(page_size=args.page_size)
    if not meetings.get("meetings"):
        print("No meetings found.")
        return
    print("Upcoming meetings:")
    for meeting in meetings["meetings"]:
        print(f"- {meeting['id']}: {meeting['topic']} at {meeting.get('start_time', 'N/A')}")


def main() -> None:
    args = _parse_args()
    assistant = ZoomAssistant(tenant_slug=args.tenant)

    if args.command == "schedule":
        _handle_schedule(assistant, args)
    elif args.command == "note":
        _handle_note(assistant, args)
    elif args.command == "summarize":
        _handle_summarize(assistant, args)
    elif args.command == "list":
        _handle_list(assistant, args)
    else:
        raise SystemExit(f"Unsupported command: {args.command}")


if __name__ == "__main__":
    main()
