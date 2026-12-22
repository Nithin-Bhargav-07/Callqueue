# System design — Callqueue

## Contract and scope

Finequs requires 30+ fictional leads, call outcomes (answered/no answer/call back/not interested), notes + optional follow-up, persisted call history, Gemini summary/interest/action/date with human confirmation, an explainable priority queue, server-secured PIN, and graceful failure. One optional improvement is draft recovery. No real calls, lending decisions, multi-user roles, or RAG.

## Components

| Component | Responsibility |
|---|---|
| React | Queue filtering; details; capture notes; review suggestions; draft and retry UI |
| FastAPI routes | Session, origin checks, validation, status codes, access control |
| Ranking | Pure backend eligibility, ordering and reasons |
| Call service | Transaction, row lock, idempotency, optimistic version, sticky exclusion |
| Gemini service | Time-bounded call, validated JSON, evidence-checked timestamp |
| PostgreSQL | Durable history, constraints, transaction isolation |

Serving a bundled frontend and REST API on one origin avoids cross-origin configuration. One service means fewer moving parts. No external AI call holds a database lock.

## Data model

```mermaid
erDiagram
  LEADS ||--o{ CALL_LOGS : records
  LEADS {
    string id PK
    string name
    string masked_phone
    int loan_amount
    string source
    string status
    string interest_level
    datetime follow_up_at
    boolean do_not_contact
    datetime last_contacted_at
    int version
    datetime created_at
    datetime updated_at
  }
  CALL_LOGS {
    string id PK
    string lead_id FK
    string request_id
    string payload_hash
    int result_version
    string outcome
    string raw_notes
    string confirmed_summary
    string confirmed_interest
    string confirmed_action
    datetime follow_up_at
    boolean do_not_contact
    datetime created_at
  }
```

UUID identifiers. Amounts are whole rupees (not floating point). Timestamps are UTC, displayed in Asia/Kolkata. Constraints enforce outcome/interest enums, nonnegative loan amount, positive version and unique (lead_id, request_id). Interest may be null; no answer is not evidence of cold interest. Null in save retains previous confirmed interest. Every new save resolves the previous callback attempt and records the caller's explicitly chosen *next* callback, if any. No invented or automatic retry times. A callback requested without time is eligible as needs arranging. A not-interested or explicit opt-out makes the lead read-only and clears next callback. Seed runs once when the leads table is empty; use one service instance at initialization.

## Ranking

Run on load, refresh, every minute in the frontend and after saving. Backend supplies rank and reason. Filter out excluded and future scheduled leads. Order: overdue/due -> unscheduled callback -> HOT -> WARM -> other eligible. Within due, earliest follow-up; other tiers, never-contacted then least recently contacted; then created timestamp and lead ID. Stable O(n log n). No loan-value scoring or sensitive demographic signals.

## Save transaction

```mermaid
sequenceDiagram
  participant UI
  participant API
  participant DB
  UI->>API: POST call + request ID + expected version
  API->>DB: SELECT lead FOR UPDATE
  API->>DB: Check same lead/request ID
  alt Matching duplicate
    API-->>UI: Original call ID
  else Different payload or stale version / excluded
    API-->>UI: 409 preserve draft
  else New valid save
    API->>DB: INSERT call and UPDATE lead
    API->>DB: COMMIT
    API-->>UI: 201 with call ID and version
  end
```

When response is lost, frontend retains exact payload and request ID; repeated request is validated against the hash. Version check occurs after idempotency check. Distinct saves at same version cannot both succeed. PostgreSQL row locks allow separate leads to be updated concurrently. SQLite local mode uses BEGIN IMMEDIATE (serialized writers), WAL, foreign keys and a busy timeout. A database error rolls back both writes. On known 409, retain raw/confirmed notes, refresh lead, and explicitly accept latest version before retrying. An excluded lead cannot receive a new call.

## AI

Provider is independent from call service. Real Gemini uses the `generateContent` REST API, with configurable model (default `gemini-3.5-flash-lite`), HTTP JSON schema and a 15-second operation deadline. Mock mode is explicit; there is no automatic fallback. Credentials stay on the server and notes are treated as untrusted data. Schema admits HOT/WARM/COLD or null; next action and evidence nullable. Only "today/tomorrow at H[:MM] AM/PM" or "YYYY-MM-DD HH:MM" are automatically parsed when verbatim evidence exists in the notes and date is future; unsupported or ambiguous schedules require manual entry. Evidence matching is not semantic proof, and caller confirmation is required. No AI ranking or auto-save. Client ignores results when notes/outcome changed; one in-flight suggestion per mounted workspace. A heuristic warns when No answer conflicts with language suggesting a conversation; it is advisory and cannot detect all contradictions. Applying a suggestion does not alter the chosen outcome. No server-side AI global pool; this intentionally does not protect distributed workload.

Provider failures are classified as quota/rate limit, unavailable model, other upstream error, timeout, incomplete response or invalid response. Logs contain a fixed category and upstream status only, not notes, credentials, provider bodies or exception text. Manual save remains available after an error. An aggregate in-memory limit allows 20 Gemini requests per 60 seconds per application process; failures count, the limit resets on restart, and it is not shared across workers or instances.

## Security and failure controls

| Risk | Control / limitation |
|---|---|
| Unauthorized access | Server validates signed cookie on data/AI endpoints |
| PIN brute force | Five failed attempts/minute per observed client address, process-local |
| Cross-site mutation | Exact Origin validation and Strict SameSite cookie |
| Secret exposure | Private environment variables; no raw responses or secrets logged |
| Injection | Pydantic, parameterized ORM and React text escaping |
| Malformed AI | Validated structured JSON, classified error and manual save |
| Excessive AI | Disable duplicate UI request, deadline, input length; provider quota handling |
| Duplicate DB writes | Unique key, row lock and payload hash |
| Lost update | Version + conflict handling |
| Partial write | Atomic transaction rollback |
| Browser refresh | Tab-scoped draft recovery, clear after success/logout |
| Server/network failure | 503, safe retry with same key; client request timeout |

This is a single-instance demo. Signed cookies are stateless and may remain valid until expiration if stolen; public deployment requires HTTPS + Secure cookies. Direct network or proxy rate limiting, revocable sessions, DB migrations, distributed tracing and redacted logs are future production work. Content-Length and schema caps are not a full reverse-proxy body limit.

## UI direction

Current enterprise product-design research emphasized compact but readable lists, restrained state color, and context that stays beside actionable rows. We adopted the patterns, not a proprietary UI: split queue and context pane, warm paper canvas, evergreen accent, compact typography, accessible labels, neutral backgrounds, amber/rust urgency. No gradients or gratuitous AI visuals.

Research references (design inspiration, not claims of formal evidence):
- https://marksandmethods.com/blog/enterprise-ui-ux-design-trends-2026
- https://dpopstudio.co/blog/crm-dashboard-design
- https://uxmagic.ai/blog/dashboard-ui-trends-2026

## Scope choices

No Alembic migration chain yet, as this is the initial fixed demo schema; future schema updates must use migrations. Draft recovery uses tab-scoped session storage. Real Gemini, hosting and walkthrough recording require the candidate's own credentials/environment. Verify actual provider and publicly hosted deployment independently before submission.

## Production telephony integration (future design, not implemented)

The challenge explicitly excludes actual calls and telephony integration. Today, a telecaller receives a lead from the prepared queue, speaks to the customer using their normal phone system, records the outcome and notes, and confirms the AI suggestion. The example leads represent inquiries originating from a website, branch, partner, campaign or referral. An API or batch import could ingest real inquiries into a production CRM; this demo is deliberately seeded instead.

A production deployment could integrate a provider such as Twilio Programmable Voice or a suitable India-compatible enterprise cloud-telephony provider:

1. CRM/loan intake creates a lead with authorized contact details and contact-consent state.
2. An authenticated caller initiates an outbound call through a backend provider API. The provider connects the agent and customer.
3. Provider status webhooks deliver call identifiers and lifecycle events (ringing, connected, completed, failed/no answer). Verify signatures, map provider call ID to lead, deduplicate event IDs and handle out-of-order delivery. Distinguish connection status from business outcomes: "completed" does not mean "customer interested."
4. With appropriate customer notice, permissions and compliance, recording or transcription may provide draft text. Restrict access; store only needed information and apply retention. Use phone numbers only in the authorized calling service; keep the UI masked.
5. Gemini summarizes authorized transcript excerpts or manual notes and proposes next action. The caller confirms the business outcome, interest, follow-up and opt-out. The existing transactional save and deterministic queue ranking remain the source of truth.

No Twilio dependency, actual provider API call, real recording, or automatic dialing was added to this assessment. A production integration needs provider selection, India-specific telecom/consent and recording review, webhook security, verified call delivery and operational testing before deployment.
