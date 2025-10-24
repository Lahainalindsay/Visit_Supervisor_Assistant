# Zoom Meeting Assistant

This project provides a lightweight orchestration layer around Zoom's REST API so a host can:

- create and share meeting links
- send email invitations through SMTP
- capture notes (manually or from transcripts)
- generate concise meeting summaries

All secrets (Zoom API + SMTP) are read from environment variables, so the assistant can run in a console, container, or scheduled automation job.

## Features

- **Zoom scheduling** – uses the [Server-to-Server OAuth](https://developers.zoom.us/docs/internal-apps/s2s-oauth/) flow to create meetings on behalf of a configured Zoom user.
- **Email invites** – optional SMTP integration that emails the join link immediately after the meeting is created.
- **Note capture** – append ad-hoc notes or ingest a plain-text transcript (for example, the live transcription that Zoom can produce).
- **Auto summaries** – quick, extractive summaries using a frequency-based algorithm (no additional AI services required). Summaries are persisted in SQLite so they can be revisited from the CLI or web dashboard.
- **Multi-tenant storage** – each organisation gets an isolated slice of the database, identified by a tenant slug. The default backend is SQLite (`data/assistant.db`), but you can point `DATABASE_URL` at another SQLite file if you prefer.

## Project layout

```
zoom_assistant/
├── main.py                     # CLI entry point
├── requirements.txt
└── zoom_assistant/             # Python package
    ├── assistant.py            # High-level façade
    ├── config.py               # Environment variable handling
    ├── email_sender.py         # SMTP invite sender
    ├── note_manager.py         # Note ingestion + summarisation
    └── zoom_api.py             # Zoom REST client
```

Runtime data is stored in `data/assistant.db` (SQLite by default).

## Prerequisites

1. **Python 3.9+**
2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. **Zoom Server-to-Server OAuth credentials** for either a user-level or account-level integration. Note the following values from the Zoom App Marketplace:

   - Account ID
   - Client ID
   - Client secret
   - Zoom user ID (or email) on whose behalf meetings will be created

4. (Optional) **SMTP credentials** if you would like the assistant to email invitations automatically.

## Configuration

Set the required secrets as environment variables before running the CLI or instantiating `ZoomAssistant` in code:

1. Copy the sample file and populate your credentials:

   ```bash
   cp .env.example .env
   # edit .env with your Zoom/SMTP secrets
   ```

2. Load them into your current shell (rerun this anytime you open a new terminal):

   ```bash
   source scripts/export_env.sh
   ```

   You can point the helper at another file if needed, e.g. `source scripts/export_env.sh path/to/other.env`.

| Purpose          | Variable                | Example                                  |
| ---------------- | ----------------------- | ---------------------------------------- |
| Zoom account     | `ZOOM_ACCOUNT_ID`       | `abc12345`                               |
| Zoom client ID   | `ZOOM_CLIENT_ID`        | `your_zoom_client_id`                    |
| Zoom client secret | `ZOOM_CLIENT_SECRET`  | `super_secret_value`                     |
| Zoom user        | `ZOOM_USER_ID`          | `user@example.com` or the numeric user ID |
| SMTP host        | `SMTP_HOST`             | `smtp.gmail.com`                         |
| SMTP port        | `SMTP_PORT` (default `587`) | `587`                                |
| SMTP username    | `SMTP_USERNAME`         | `bot@example.com`                        |
| SMTP password    | `SMTP_PASSWORD`         | (app password or integration secret)     |
| From address     | `SMTP_FROM`             | `bot@example.com`                        |
| TLS toggle       | `SMTP_USE_TLS` (default `true`) | `true`/`false`                   |
| Web dashboard user | `WEB_USERNAME`        | `supervisor`                             |
| Web dashboard password | `WEB_PASSWORD`    | `choose_a_strong_password`               |
| Web dashboard tenant | `WEB_TENANT_SLUG` (default `default`) | `acme`             |
| Database location | `DATABASE_URL` (optional) | `sqlite:///data/assistant.db`      |

> If SMTP variables are omitted, the assistant still creates meetings and stores notes; it simply skips sending emails.

You can optionally override the Zoom endpoints via `ZOOM_BASE_URL` and `ZOOM_OAUTH_URL`, which is useful for testing against mock servers.

### Multi-tenant overview

- Every company/organisation is identified by a tenant slug (for example `acme`, `globex`, `default`).
- The CLI accepts `--tenant <slug>` to scope operations. The web dashboard reads `WEB_TENANT_SLUG`.
- Notes, summaries, and meeting metadata are isolated per tenant inside the SQLite database.
- Point `DATABASE_URL` at a different SQLite file if you need dedicated storage per environment (the current release supports SQLite URLs only).
- Legacy JSON files in `data/notes/` and `data/summaries/` are no longer read automatically—migrate them into the database if you still need that history.

## Usage

Activate your environment (for example, with `python -m venv .venv && source .venv/bin/activate`), ensure your environment variables are set, then run:

```bash
python main.py <command> [options]
```

Pass `--tenant <slug>` to scope actions to a specific organisation. The default slug is `default`.

### Schedule a meeting

```bash
python main.py --tenant acme schedule \
  --topic "Weekly Stand-up" \
  --start 2024-07-15T15:00:00Z \
  --duration 30 \
  --agenda "Project updates and blockers" \
  --invite alice@example.com bob@example.com
```

Output includes the join/start URLs. If SMTP details are configured, invite emails are dispatched automatically.

### Add notes during a meeting

```bash
python main.py --tenant acme note --meeting-id 123456789 --text "Discussed migration timeline."
```

To ingest an exported transcript (each line is appended as a note):

```bash
python main.py --tenant acme note --meeting-id 123456789 --transcript /path/to/transcript.txt
```

Notes are persisted in the SQLite database (`data/assistant.db` by default).

#### Structured visit observations

For court-compliant visit summaries, record observations as short, factual statements that start with a category label. Examples:

```bash
python main.py --tenant acme note --meeting-id 123456789 --text "Date: 2024-07-01"
python main.py --tenant acme note --meeting-id 123456789 --text "Time: 10:00 AM"
python main.py --tenant acme note --meeting-id 123456789 --text "Location: Family Resource Center"
python main.py --tenant acme note --meeting-id 123456789 --text "Attendees: Jamie (child), Taylor (parent), Alex (supervisor)"
python main.py --tenant acme note --meeting-id 123456789 --text "Parent-Child Relationship: Parent maintained eye contact and responded calmly to child questions."
python main.py --tenant acme note --meeting-id 123456789 --text "Activities: Read picture book together; parent asked child to choose the story."
python main.py --tenant acme note --meeting-id 123456789 --text "Communication: Parent used clear language and acknowledged child's feelings."
python main.py --tenant acme note --meeting-id 123456789 --text "Physical Needs: Parent provided snack and ensured child washed hands."
python main.py --tenant acme note --meeting-id 123456789 --text "Emotional Needs: Parent comforted child when they became upset about leaving."
python main.py --tenant acme note --meeting-id 123456789 --text "Interventions: Supervisor reminded parent to maintain appropriate topics."
python main.py --tenant acme note --meeting-id 123456789 --text "Compliance: No policy violations observed."
```

Stick to observable facts—avoid recommendations or personal opinions. Any notes that do not include a recognised label are grouped under “Factual Notes” in the summary for later review.

### Generate a summary for the host

```bash
python main.py --tenant acme summarize --meeting-id 123456789 --sentences 5
```

The summary prints to stdout and is stored in the database so it can be re-opened later from the dashboard. It follows the supervised-visit template:

- Basic Information (date, time, location)
- Attendees
- Observations of Interaction (parent-child relationship, activities, communication)
- Fulfillment of Needs (physical and emotional)
- Interventions
- Compliance
- Factual Notes (any additional labelled observations)

Use `--sentences` to cap how many entries from each section appear in the report (default 5).

#### Agent summary checklist

When compiling a visit summary, ensure the report addresses:

- Indicators of the parent-child bond, including closeness, expressed or demonstrated affection, and willingness to spend time together.
- Whether the parent arrived on time and appeared mentally and physically prepared by focusing on the child, bringing topics or jokes, or sharing items such as family pets or pictures.
- How that preparation translated into child-centered engagement (e.g. drawing, games, reading, homework help, or collaborative video activities).
- Whether conversations and activities stayed age appropriate and child-appropriate.
- How the visit concluded, including any time call for ending and whether the next visit timing or a warm goodbye was communicated.
- Follow-up on promises, such as providing updates on gifts or confirming their delivery.

### List upcoming meetings

```bash
python main.py --tenant acme list --page-size 10
```

### Run the web dashboard (FastAPI)

The project ships with a lightweight FastAPI UI so supervisors can add notes and generate summaries without using the CLI:

1. Install dependencies (if you have not already):

   ```bash
   pip install -r requirements.txt
   ```

2. Set the dashboard credentials and tenant slug (replace the examples with your own values):

   ```bash
   export WEB_USERNAME=supervisor
   export WEB_PASSWORD=choose_a_strong_password
   export WEB_TENANT_SLUG=acme
   ```

3. Start the development server:

   ```bash
   uvicorn zoom_assistant.webapp:app --reload
   ```

4. Open `http://127.0.0.1:8000/` in a browser and sign in with the credentials you just set. You can:

   - Record a labelled observation note.
   - Upload a plain-text transcript (one line per utterance).
   - Generate and view the visit summary; results are saved in the tenant's slice of the database.

If you deploy the app, add authentication (VPN, reverse proxy auth, etc.) before exposing it beyond your trusted network because stored notes may contain sensitive information.

### Containerised deployment

You can run the same dashboard via Docker, which keeps dependencies isolated and mounts the local `data/` directory for persistence:

1. Populate `.env` with the Zoom, SMTP (optional), and web credentials. At minimum set `WEB_USERNAME`, `WEB_PASSWORD`, and `WEB_TENANT_SLUG` plus the required Zoom variables (see `.env.example`).
2. Build and start the container:

   ```bash
   docker compose up --build
   ```

3. Visit `http://127.0.0.1:8000/` and authenticate with the configured credentials. Notes and summaries stay in your host-mounted `data/assistant.db`, so they survive container restarts.

## Extending the assistant

- Integrate a speech-to-text pipeline (Zoom Cloud Recording, Zoom Events webhook, or custom transcription) and feed results into `note_manager.ingest_transcript_file`.
- Replace the extractive summariser with an LLM call once your compliance requirements permit external AI services.
- Deploy the CLI as a scheduled job (e.g. cron, AWS Lambda) or wrap it in a web service to power a Slack bot or internal dashboard.

## Testing tips

- Point `ZOOM_BASE_URL` to a mocked API (e.g. using [prism](https://github.com/stoplightio/prism) or [httpretty](https://httpretty.readthedocs.io/)) during development to avoid consuming Zoom rate limits.
- Use `.env` files together with `direnv` or `python-dotenv` if you prefer not to export secrets globally.

## Caveats

- Zoom enforces account-level permissions for Server-to-Server OAuth apps. Ensure the app has the `meeting:write:admin` and `meeting:read:admin` scopes.
- SMTP credentials often require application-specific passwords (e.g. Gmail App Passwords).
- The note summariser is deliberately lightweight; for high-quality summaries consider integrating with dedicated NLP services.
