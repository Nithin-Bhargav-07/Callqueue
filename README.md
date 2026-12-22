# Callqueue

An AI-assisted call management workspace for lending teams, built for the Finequs Engineering Internship Challenge.

Callqueue helps a telecaller decide who to contact next, record call outcomes, and turn unstructured conversation notes into editable follow-up suggestions. It combines deterministic lead prioritization with Gemini-powered information extraction, while keeping all final decisions under the caller's control.

![Callqueue dashboard](docs/images/dashboard.png)

[Screenshots: Login](docs/images/login.png) · [AI review](docs/images/ai-review.png) · [Mobile layout](docs/images/mobile.png)

## Features

- **Prioritized call queue:** overdue callbacks and interested leads are surfaced first, with an explicit reason for each priority.
- **Lead workspace:** searchable leads, loan details, contact status, scheduled callbacks, and previous call history.
- **Call logging:** record answered calls, unanswered calls, callback requests, and declined enquiries.
- **Gemini assistance:** generate a concise summary, interest classification, suggested next action, and follow-up date when supported by the notes.
- **Human review:** callers can correct, apply, or ignore AI suggestions before saving. AI never writes directly to the database.
- **Persistent history:** call logs and lead updates are committed together, with protection against duplicate submissions and stale edits.
- **Graceful failure handling:** manual call logging remains available if Gemini is unavailable or returns invalid output.
- **Draft recovery:** unsaved call notes and pending save identifiers survive page refreshes within the same browser tab.
- **PIN-protected access:** server-side authentication protects lead data and write operations.

## Scope and data

The application is designed for a single telecaller. It initializes an empty database with 32 fictional leads, including overdue callbacks, pending enquiries, interested customers, and opted-out leads. All phone numbers are masked and non-dialable.

Lead ingestion is simulated through database seeding. A production system could receive leads from a CRM, website enquiry forms, branch systems, or a dedicated ingestion API. Lead creation and imports, actual phone calls, recording and transcription, multi-user management, and loan processing are outside the scope of this project.

## Technology stack

| Layer | Technology |
| --- | --- |
| Frontend | React, TypeScript, Vite |
| Backend | Python 3.12, FastAPI |
| Database | PostgreSQL 16, SQLAlchemy; SQLite for local development |
| AI | Google Gemini API (`generateContent`), Gemini 3.5 Flash-Lite |
| Validation | Pydantic |
| Testing | pytest, Playwright |
| Tooling | Docker, Docker Compose, Ruff, Prettier |

## Getting started

### Docker Compose

**Prerequisites:** Docker Engine or Docker Desktop with Docker Compose v2.

1. Obtain the repository and open a terminal in its root directory.
2. Copy `.env.example` to `.env`. If an environment file already exists, retain its existing values rather than overwriting it.
3. Configure `APP_PIN`, `SESSION_SECRET`, and the AI settings. Use a private numeric PIN of at least six digits and an independent random session secret of at least 32 characters. If Python is installed, generate a secret with:

   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

4. Start the application:

   ```bash
   docker compose up -d --build
   ```

5. Open [http://localhost:8000](http://localhost:8000) and sign in using the configured PIN.

Docker Compose starts the application and PostgreSQL, with a named volume for persistence. On the first startup, the backend creates the tables and seeds an empty database. Subsequent restarts preserve records and call history.

```bash
# View application logs
docker compose logs -f app
# Apply changes to application environment variables
docker compose up -d --force-recreate app
# Stop services without deleting the database
docker compose down
```

### Environment variables

| Variable | Description |
| --- | --- |
| `APP_PIN` | Private numeric PIN (at least six digits). Required. |
| `SESSION_SECRET` | Independent random signing secret (at least 32 characters). Required. |
| `DATABASE_URL` | SQLAlchemy database URL. Native default: `sqlite:///./callqueue.db`. Docker Compose supplies its own PostgreSQL URL. |
| `APP_ORIGIN` | Exact application origin. For Docker local development: `http://localhost:8000`. |
| `SECURE_COOKIE` | `false` for local HTTP; `true` for hosted HTTPS. |
| `AI_MODE` | `gemini` for live Gemini; `mock` for explicitly labelled local testing. |
| `GEMINI_API_KEY` | Google Gemini API credential. Required for live AI suggestions. |
| `GEMINI_MODEL` | Configurable Gemini model; default `gemini-3.5-flash-lite`. |

To enable live AI, set `AI_MODE=gemini` and provide your Gemini API key in `.env`. Mock mode can be used without an API key. Never commit `.env` or embed credentials in frontend code.

### Native development (without Docker)

**Prerequisites:** Python 3.12 and Node.js 24.

Create and activate a virtual environment:

```bash
python -m venv .venv
```

On macOS/Linux, run `source .venv/bin/activate`. On Windows PowerShell, run `.\.venv\Scripts\Activate.ps1`.

Install dependencies and build the frontend:

```bash
python -m pip install -r requirements-dev.txt
npm --prefix frontend ci
npm --prefix frontend run build
```

Create `.env` from `.env.example` if it does not exist, complete the required values, and run:

```bash
python -m uvicorn app.main:create_app --factory --app-dir backend --env-file .env --host 127.0.0.1 --port 8000
```

Open [http://localhost:8000](http://localhost:8000). Native development uses SQLite by default; set `DATABASE_URL` to a dedicated PostgreSQL connection string to use PostgreSQL instead.

For frontend hot reload, set `APP_ORIGIN=http://localhost:5173`, restart the backend, and run `npm --prefix frontend run dev` in a separate terminal. Open [http://localhost:5173](http://localhost:5173).

## System design

```mermaid
flowchart LR
    U[Telecaller] --> F[React workspace]
    F <-->|Same-origin REST API| A[FastAPI authentication and validation]
    A --> R[Deterministic ranking service]
    A --> C[Transactional call service]
    A --> G[AI suggestion service]
    R --> P[(PostgreSQL)]
    C <--> P
    G -->|Structured extraction| M[Gemini API]
    M --> G
    G -->|Validated suggestions| A
```

FastAPI serves the compiled React application and its API from the same origin. Ranking, authentication, persistence, and AI processing are handled on the server. Gemini is used only for extracting information from call notes, not for deciding queue priority or updating lead records.

### Lead prioritization

Leads opted out of contact, marked not interested, or scheduled for a future callback are excluded from the active queue. They remain available in the relevant lead views.

Eligible leads are ordered as follows:

| Priority | Condition |
| --- | --- |
| 1 | Callback is due or overdue |
| 2 | Callback requested without a scheduled time |
| 3 | Hot interest |
| 4 | Warm interest |
| 5 | Remaining eligible leads |

Due callbacks are ordered by earliest scheduled date and time. Within other priority groups, less recently contacted leads are prioritized, followed by creation time and a stable lead identifier for deterministic tie-breaking.

The queue is recalculated from stored lead state and current time. Each ranked lead has an explainable priority reason; no LLM-generated ranking score is used.

### Data model and consistency

The database contains two main tables:

- `leads`: current lead details, contact status, interest, scheduled follow-up, opt-out state, and a version counter.
- `call_logs`: historical interactions, original notes, confirmed summaries and actions, follow-up information, and a request identifier.

Saving a call locks the PostgreSQL lead row, checks the request identifier and version, inserts the call log, and updates the lead within one transaction. If either write fails, the entire transaction is rolled back.

A unique request identifier scoped to the lead prevents duplicate logs when a request is retried. An identical repeated request returns the original result; reuse with different data or an outdated lead version returns a conflict. This protects against accidental repeated submissions and overlapping edits from multiple browser tabs.

### AI integration

1. The caller selects an outcome and enters conversation notes.
2. The backend sends the notes and outcome to Gemini using the `generateContent` REST API.
3. Gemini returns structured JSON containing a summary, interest level, suggested next action, and verbatim callback-time evidence.
4. The backend validates the response with Pydantic and parses supported date expressions. Unsupported or ambiguous dates remain unset; unknown interest can remain null rather than be fabricated.
5. The caller reviews the suggestion, makes corrections if necessary, and confirms the call information before saving.

Callback dates are interpreted in Indian Standard Time (IST). The date parser intentionally supports a narrow set of explicit expressions, such as `tomorrow at 11 am` and an ISO-style date plus time. Other expressions require manual confirmation.

The AI does not change the chosen call outcome, contact customers, access tools, or execute database operations. A lightweight warning flags some contradictions between the selected outcome and notes, but it is not a comprehensive inconsistency detector.

### Failure handling

| Scenario | Application behavior |
| --- | --- |
| Gemini timeout or unavailable model | Display an error; retain notes and allow manual save. |
| Gemini rate limit or invalid/incomplete output | Reject the suggestion without modifying confirmed fields. |
| Repeated generation clicks | Disable generation while a request is in progress in the current UI. |
| Duplicate save request | Return the original successful result if the request and payload match. |
| Concurrent or stale edit | Reject the conflicting write and preserve the user's draft. |
| Database write failure | Roll back the transaction and allow retry. |
| Refresh or ambiguous network failure | Retain the tab-scoped draft and pending save identifier for recovery. |

Gemini requests have a 15-second timeout. Live AI failures never silently switch to mock mode. Diagnostics distinguish failure categories and upstream HTTP status without logging credentials, call notes, or raw provider response bodies.

## Security and operational considerations

- Authentication uses a server-validated PIN and an expiring, signed session cookie with `HttpOnly`, `SameSite=Strict`, and `Secure` when served over HTTPS.
- Data endpoints require authentication, and state-changing requests receive same-origin validation.
- Login attempts are throttled. An aggregate limit of 20 Gemini requests per minute is enforced in memory per application process.
- Request fields are validated with Pydantic and database operations use SQLAlchemy ORM queries.
- Secrets are supplied through environment variables; neither the PIN nor Gemini key is bundled into the frontend.
- Browser drafts are stored in tab-scoped `sessionStorage` and cleared after confirmed saves or logout. Only fictional data should be entered.

The in-memory limits are appropriate for this single-process assessment deployment; they are not distributed and reset on process restart. Public deployments should use HTTPS and exclusively fictional records.

## API overview

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Process liveness check |
| `POST` | `/api/auth/login` | Authenticate using the configured PIN |
| `POST` | `/api/auth/logout` | Clear the session cookie |
| `GET` | `/api/auth/session` | Check authentication and configured AI mode |
| `GET` | `/api/leads` | Retrieve leads with priority reasons |
| `GET` | `/api/leads/{lead_id}/calls` | Retrieve call history |
| `POST` | `/api/leads/{lead_id}/calls` | Persist confirmed call details |
| `POST` | `/api/ai/suggestions` | Generate reviewable AI suggestions |

For request and response details, see [API documentation](docs/API.md).

## Testing and verification

The test suite covers ranking and tie-breaking, opt-out exclusion, persistence, transactional rollback, duplicate submissions, concurrent writes, invalid input, authentication, AI response validation, timeout and quota handling, and manual fallback.

With development dependencies installed, run the following from the repository root:

```bash
python -m pytest
python -m ruff check backend scripts
npm --prefix frontend run build
npm --prefix frontend run format:check
```

To run against an isolated PostgreSQL database where `pgserver` is supported:

```bash
python -m pip install pgserver
python -m pytest --postgres
```

For automated browser workflows:

```bash
python -m pip install playwright
python -m playwright install chromium
npm --prefix frontend run build
python scripts/browser_smoke.py
```

The browser script uses a temporary database and test-only PIN. Live Gemini requests have been verified locally using fictional inputs; provider error paths are tested with mocked responses to avoid dependence on external quotas and outages. See [testing documentation](docs/TESTING.md) for recorded results and limitations.

### Reviewer walkthrough

| Scenario | Steps and expected result |
| --- | --- |
| Overdue callback | Select the first ranked overdue lead and inspect its priority reason. |
| Not-interested lead | Record a Not interested outcome and save. The lead leaves the active queue; its history remains in Do not contact. |
| Human correction | Enter `Customer is interested. Call tomorrow at 10 AM.` and generate a suggestion. Apply it, change the interest or summary, then save. The corrected values appear in history. |
| AI outage | In a local instance configured with `AI_MODE=mock`, open AI test controls and select Simulate API failure. Enter notes and request a suggestion. Confirm the notes remain intact, then save manually. |
| Draft recovery | Enter unsaved notes and refresh the same tab. Confirm the draft is restored. |

## Deployment

The application can be deployed as a single Docker web service with an external PostgreSQL database. The frontend and backend are served by the same service.

For deployment on [Render](https://render.com/docs/docker) with [Neon PostgreSQL](https://neon.com/docs/connect/connect-securely):

1. Create a dedicated PostgreSQL database for the application and retain the connection string privately. Enable TLS certificate verification using compatible client settings (for example, `sslmode=verify-full&sslrootcert=system` with a compatible libpq and trust store).
2. Push the repository without credentials, local databases, virtual environments, dependencies, or generated build output.
3. Create a Docker Web Service on Render using the repository root and `./Dockerfile`. Leave the Docker command unset and configure `/health` as the health-check path. The Dockerfile uses the platform-provided `PORT`. The health endpoint checks liveness, not database readiness.
4. Configure `DATABASE_URL`, `APP_PIN`, `SESSION_SECRET`, `APP_ORIGIN` (the exact HTTPS service origin, without a trailing slash), `SECURE_COOKIE=true`, `AI_MODE=gemini`, `GEMINI_API_KEY`, and optionally `GEMINI_MODEL` in the hosting environment.
5. Use one instance and one application worker for the process-local throttling strategy.
6. Deploy and verify login, database persistence, live AI, and the reviewer scenarios over HTTPS. Share the PIN privately.

Use a dedicated database: startup creates tables and seeds the initial records when there are no leads. Hosting availability and the hosted application require separate verification.

## Project structure

```text
.
├── backend/
│   ├── app/                # API, authentication, ranking, AI, persistence
│   └── tests/              # Backend regression tests
├── frontend/
│   ├── src/                # React workspace and components
│   └── package.json
├── docs/
│   ├── DESIGN.md           # System design and engineering decisions
│   ├── API.md              # API reference
│   ├── TESTING.md          # Verification and acceptance tests
│   └── images/             # Application screenshots
├── scripts/
│   └── browser_smoke.py    # Automated browser workflows
├── .env.example
├── compose.yaml
├── Dockerfile
├── requirements.txt
└── requirements-dev.txt
```

## Design trade-offs and limitations

This project prioritizes a focused, reliable call workflow over a broader CRM. Deterministic ranking is explainable and independent of AI availability. PostgreSQL provides transactional consistency, while SQLite simplifies local development. The application uses two tables and initial schema creation rather than a migration framework for this fixed assessment scope.

The application is not a production lending system. It uses a single shared PIN, process-local rate limits, and no server-side session revocation store. The date parser is intentionally limited, and schema validation cannot guarantee that an AI summary is factually correct. The 16 KiB request-size check depends on `Content-Length` and does not independently bound chunked request bodies; a production deployment should enforce request limits at the edge. Browser draft storage is also unsuitable for sensitive customer information without additional privacy safeguards.

Future improvements would include authenticated lead ingestion with deduplication, schema migrations, revocable sessions and role-based access, distributed quota controls, monitoring, and appropriate privacy and audit controls before any real customer records are handled.

## AI tool usage

I used ChatGPT and OpenAI Codex as development assistants throughout this project. I provided the initial problem direction, system design and scope decisions and prioritized concurrency, data consistency, security, and graceful degradation based on the assignment's requirements.

The tools assisted with implementation, code review, UI refinements, documentation, test development, and debugging. I evaluated the proposed approaches, reduced unnecessary complexity, reviewed the application behaviour, ran it locally and investigated and verified the live Gemini integration.

AI assistance accelerated development, while the engineering decisions, validation, and responsibility for understanding the submitted implementation remained central to my workflow.
