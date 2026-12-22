# API contract

Same origin; JSON. Mutation requests must include the configured Origin. Session cookie required except /auth/login, /auth/logout, /auth/session and /health.

| Endpoint | Method | Result |
|---|---|---|
| /health | GET | Process liveness, not DB readiness |
| /api/auth/login | POST | {pin} -> authenticated + HttpOnly cookie |
| /api/auth/logout | POST | Clear cookie |
| /api/auth/session | GET | authenticated and ai_mode |
| /api/leads | GET | all leads incl rank, priority_reason, server_time |
| /api/leads/{id}/calls | GET | chronological history (newest first) |
| /api/leads/{id}/calls | POST | 201 call_id, lead_id, version, duplicate |
| /api/ai/suggestions | POST | validated suggestion, source, optional callback evidence |

Call save payload example:
```json
{
  "request_id": "f9c8115e-ffec-4bbf-8f32-8d05a71cfbd0",
  "version": 1,
  "outcome": "CALL_BACK",
  "raw_notes": "Customer asked for another call.",
  "confirmed_summary": "Callback requested.",
  "confirmed_interest": "WARM",
  "confirmed_action": "Arrange callback",
  "follow_up_at": null,
  "do_not_contact": false
}
```

AI request: { "notes": "Customer interested; call tomorrow at 10 AM.", "outcome": "CALL_BACK", "simulate_failure": false }. simulate_failure is only acted on when the backend is explicitly configured as mock. AI results never mutate leads. Suggested follow_up_at is ISO-8601 (timezone offset).

Common errors: 401 authentication, 403 invalid Origin, 404 missing lead, 409 stale version/excluded/request conflict, 422 validation (including past follow-up), 429 upstream quota (`AI_RATE_LIMIT`), local Gemini request limit (`AI_LOCAL_RATE_LIMIT`) or login throttling, 503 database or AI failure, 504 AI timeout. The local limit allows 20 Gemini requests per 60 seconds per process; it resets on restart. Error body contains code and message, no raw stack trace.
