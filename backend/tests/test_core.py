from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import httpx
from app import ai
from app.main import create_app
from app.models import Lead, utcnow
from app.ranking import ranked
from app.security import COOKIE, signature
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


def leads(client):
    return client.get("/api/leads").json()["leads"]


def first(client):
    return leads(client)[0]


def payload(lead, **changes):
    return {
        "request_id": str(uuid4()),
        "version": lead["version"],
        "outcome": "ANSWERED",
        "raw_notes": "Customer is interested.",
        "confirmed_interest": "HOT",
        **changes,
    }


def save(client, lead, data):
    return client.post(f"/api/leads/{lead['id']}/calls", json=data)


def history(client, lead):
    return client.get(f"/api/leads/{lead['id']}/calls").json()["calls"]


def test_ranked_order_and_seed(client):
    rows = leads(client)
    assert len(rows) == 32
    assert rows[0]["rank"] == 1 and "due" in rows[0]["priority_reason"]
    assert all(r["follow_up_at"] for r in rows[:4])
    assert all(r["rank"] is None for r in rows if r["do_not_contact"])
    assert all(
        r["rank"] is None
        for r in rows
        if r["priority_reason"] == "Future callback scheduled"
    )
    assert [r["rank"] for r in rows if r["rank"]] == list(range(1, 25))


def test_ties_are_stable():
    now = utcnow()
    common = {
        "name": "Fictional",
        "masked_phone": "XXXXXX0000",
        "loan_amount": 1,
        "source": "Test",
        "status": "ANSWERED",
        "interest_level": "HOT",
        "do_not_contact": False,
        "created_at": now,
        "updated_at": now,
        "version": 1,
    }
    a = Lead(id="a", **common)
    b = Lead(id="b", **common)
    c = Lead(
        id="c",
        **{**common, "status": "CALL_BACK"},
        follow_up_at=now - timedelta(hours=1),
    )
    assert list(ranked([b, c, a], now)) == ["c", "a", "b"]


def test_save_persists_and_excludes(client):
    lead = first(client)
    before = len(history(client, lead))
    assert (
        save(client, lead, payload(lead, outcome="NOT_INTERESTED")).status_code == 201
    )
    after = next(row for row in leads(client) if row["id"] == lead["id"])
    assert (
        after["rank"] is None
        and after["do_not_contact"]
        and after["follow_up_at"] is None
    )
    assert len(history(client, lead)) == before + 1
    assert save(client, after, payload(after)).status_code == 409


def test_concurrent_duplicate_is_one_record(client):
    lead = first(client)
    data = payload(lead)
    before = len(history(client, lead))
    barrier = Barrier(2)

    def submit():
        barrier.wait(timeout=5)
        return save(client, lead, data)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        responses = [f.result(timeout=15) for f in futures]
    assert [r.status_code for r in responses] == [201, 201]
    assert responses[0].json()["call_id"] == responses[1].json()["call_id"]
    assert len(history(client, lead)) == before + 1
    assert save(client, lead, {**data, "raw_notes": "Different"}).status_code == 409


def test_concurrent_distinct_saves_one_conflicts(client):
    lead = first(client)
    before = len(history(client, lead))
    barrier = Barrier(2)

    def submit():
        barrier.wait(timeout=5)
        return save(client, lead, payload(lead))

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = [pool.submit(submit), pool.submit(submit)]
        results = [f.result(timeout=15) for f in responses]
    assert sorted(r.status_code for r in results) == [201, 409]
    assert len(history(client, lead)) == before + 1


def test_atomic_rollback(client):
    lead = first(client)
    before = len(history(client, lead))

    def fault(session, context):
        raise SQLAlchemyError("test rollback after flush")

    event.listen(Session, "after_flush", fault)
    try:
        assert save(client, lead, payload(lead)).status_code == 503
    finally:
        event.remove(Session, "after_flush", fault)
    assert len(history(client, lead)) == before
    assert (
        next(row for row in leads(client) if row["id"] == lead["id"])["version"]
        == lead["version"]
    )


def test_mock_suggestion_then_human_correction(client):
    lead = first(client)
    result = client.post(
        "/api/ai/suggestions",
        json={
            "notes": "Customer interested. Call tomorrow at 10 AM.",
            "outcome": "CALL_BACK",
        },
    )
    assert result.status_code == 200
    suggestion = result.json()
    assert (
        suggestion["source"] == "mock"
        and suggestion["interest_level"] == "HOT"
        and suggestion["follow_up_at"]
    )
    assert (
        save(
            client,
            lead,
            payload(
                lead,
                outcome="CALL_BACK",
                confirmed_interest="WARM",
                follow_up_at=suggestion["follow_up_at"],
            ),
        ).status_code
        == 201
    )
    assert history(client, lead)[0]["confirmed_interest"] == "WARM"
    assert next(row for row in leads(client) if row["id"] == lead["id"])["rank"] is None


def test_ai_failure_then_manual_save(client):
    lead = first(client)
    notes = "Customer requested callback later."
    result = client.post(
        "/api/ai/suggestions",
        json={"notes": notes, "outcome": "CALL_BACK", "simulate_failure": True},
    )
    assert result.status_code == 503
    assert (
        save(
            client, lead, payload(lead, outcome="CALL_BACK", raw_notes=notes)
        ).status_code
        == 201
    )
    assert history(client, lead)[0]["raw_notes"] == notes


def test_malformed_gemini_and_manual_save(settings, monkeypatch):
    original = httpx.AsyncClient
    monkeypatch.setattr(
        ai.httpx,
        "AsyncClient",
        lambda **kwargs: original(
            **kwargs,
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    200,
                    json={
                        "candidates": [
                            {"content": {"parts": [{"text": "this is not JSON"}]}}
                        ]
                    },
                )
            ),
        ),
    )
    with TestClient(
        create_app(
            replace(settings, ai_mode="gemini", gemini_api_key="test-provider-key")
        ),
        headers={"Origin": settings.origin},
    ) as c:
        assert c.post("/api/auth/login", json={"pin": settings.pin}).status_code == 200
        assert (
            c.post(
                "/api/ai/suggestions",
                json={"notes": "Call later.", "outcome": "CALL_BACK"},
            ).status_code
            == 503
        )
        assert save(c, first(c), payload(first(c))).status_code == 201


def test_unsupported_date_not_invented(client):
    data = client.post(
        "/api/ai/suggestions",
        json={"notes": "Customer asked me to call later.", "outcome": "CALL_BACK"},
    ).json()
    assert data["follow_up_at"] is None
    assert ai.extract_follow_up("tomorrow at 10 AM", "Call later", utcnow()) is None


def test_auth_origin_and_throttle(settings):
    with TestClient(create_app(settings), headers={"Origin": settings.origin}) as c:
        assert c.get("/api/leads").status_code == 401
        for _ in range(5):
            assert (
                c.post("/api/auth/login", json={"pin": "incorrect"}).status_code == 401
            )
        assert c.post("/api/auth/login", json={"pin": settings.pin}).status_code == 429
    with TestClient(create_app(settings), headers={"Origin": settings.origin}) as c:
        response = c.post("/api/auth/login", json={"pin": settings.pin})
        assert "httponly" in response.headers["set-cookie"].lower()
        assert "samesite=strict" in response.headers["set-cookie"].lower()
        assert (
            c.post(
                "/api/ai/suggestions",
                headers={"Origin": "https://evil.example"},
                json={"notes": "Test", "outcome": "ANSWERED"},
            ).status_code
            == 403
        )
        assert c.post("/api/auth/logout", json={}).status_code == 200
        assert c.get("/api/leads").status_code == 401


def test_secure_cookie_and_expired_session(settings):
    secure = replace(settings, origin="https://testserver", secure_cookie=True)
    with TestClient(
        create_app(secure), base_url=secure.origin, headers={"Origin": secure.origin}
    ) as c:
        response = c.post("/api/auth/login", json={"pin": secure.pin})
        cookie = response.headers["set-cookie"].lower()
        assert (
            "secure" in cookie and "httponly" in cookie and "samesite=strict" in cookie
        )
        assert c.get("/api/leads").status_code == 200
        value = "1.test-nonce"
        c.cookies.set(
            COOKIE,
            f"{value}.{signature(secure.session_secret, value)}",
            domain="testserver.local",
            path="/",
        )
        assert c.get("/api/leads").status_code == 401


def test_invalid_fields_and_past_date(client):
    lead = first(client)
    assert save(client, lead, payload(lead, outcome="BOGUS")).status_code == 422
    assert (
        save(
            client,
            lead,
            payload(lead, follow_up_at=(utcnow() - timedelta(days=1)).isoformat()),
        ).status_code
        == 422
    )


def test_real_provider_contract_success_and_failures(settings, monkeypatch):
    original = httpx.AsyncClient
    replies = iter(["ok", "quota", "timeout"])

    def respond(request):
        assert request.headers["x-goog-api-key"] == "test-provider-key"
        assert "generateContent" in str(request.url)
        reply = next(replies)
        if reply == "quota":
            return httpx.Response(429)
        if reply == "timeout":
            raise httpx.ReadTimeout("test timeout")
        import json

        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "summary": "Customer is interested.\nRequested callback.",
                                            "interest_level": "HOT",
                                            "suggested_action": "Arrange callback",
                                            "follow_up_evidence": "tomorrow at 10 AM",
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(
        ai.httpx,
        "AsyncClient",
        lambda **kwargs: original(**kwargs, transport=httpx.MockTransport(respond)),
    )
    with TestClient(
        create_app(
            replace(settings, ai_mode="gemini", gemini_api_key="test-provider-key")
        ),
        headers={"Origin": settings.origin},
    ) as c:
        assert c.post("/api/auth/login", json={"pin": settings.pin}).status_code == 200
        data = {"notes": "Interested. Call tomorrow at 10 AM.", "outcome": "CALL_BACK"}
        result = c.post("/api/ai/suggestions", json=data)
        assert result.status_code == 200
        assert result.json()["source"] == "gemini" and result.json()["follow_up_at"]
        assert "\n" not in result.json()["summary"]
        assert c.post("/api/ai/suggestions", json=data).status_code == 429
        assert c.post("/api/ai/suggestions", json=data).status_code == 504
