import json
from dataclasses import replace

import httpx
import pytest
from app import ai
from app.main import create_app
from fastapi.testclient import TestClient


def test_single_instance_ai_rate_limit(settings, monkeypatch):
    calls = []

    async def generate(_settings, data, _now):
        calls.append(data.notes)
        return {"source": "gemini"}

    monkeypatch.setattr(ai, "generate", generate)
    with TestClient(
        create_app(replace(settings, ai_mode="gemini", gemini_api_key="test-key")),
        headers={"Origin": settings.origin},
    ) as client:
        data = {"notes": "Test", "outcome": "ANSWERED"}
        assert client.post("/api/ai/suggestions", json=data).status_code == 401
        assert (
            client.post("/api/auth/login", json={"pin": settings.pin}).status_code
            == 200
        )
        for _ in range(20):
            assert client.post("/api/ai/suggestions", json=data).status_code == 200
        response = client.post("/api/ai/suggestions", json=data)
        assert response.status_code == 429
        assert response.json()["code"] == "AI_LOCAL_RATE_LIMIT"
        assert len(calls) == 20


@pytest.mark.parametrize(
    ("notes", "outcome", "interest", "evidence", "has_time"),
    [
        ("Customer is interested.", "ANSWERED", "HOT", None, False),
        ("Customer is not interested.", "NOT_INTERESTED", "COLD", None, False),
        ("Call tomorrow at 11 am.", "CALL_BACK", None, "tomorrow at 11 am", True),
        ("Call sometime next week.", "CALL_BACK", None, None, False),
        ("Customer asked for information.", "ANSWERED", None, None, False),
        ("The customer said he is not interested.", "NO_ANSWER", "COLD", None, False),
    ],
)
def test_provider_scenarios(
    settings, monkeypatch, notes, outcome, interest, evidence, has_time
):
    original = httpx.AsyncClient
    suggestion = {
        "summary": notes,
        "interest_level": interest,
        "suggested_action": None,
        "follow_up_evidence": evidence,
    }

    def respond(request):
        assert outcome in request.read().decode()
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": json.dumps(suggestion)}]},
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
        create_app(replace(settings, ai_mode="gemini", gemini_api_key="test-key")),
        headers={"Origin": settings.origin},
    ) as client:
        assert (
            client.post("/api/auth/login", json={"pin": settings.pin}).status_code
            == 200
        )
        result = client.post(
            "/api/ai/suggestions", json={"notes": notes, "outcome": outcome}
        )
        assert result.status_code == 200
        assert result.json()["interest_level"] == interest
        assert bool(result.json()["follow_up_at"]) == has_time
        assert result.json()["source"] == "gemini"


@pytest.mark.parametrize(
    ("reply", "status", "code"),
    [
        (httpx.Response(404), 503, "AI_MODEL_UNAVAILABLE"),
        (httpx.Response(429), 429, "AI_RATE_LIMIT"),
        (httpx.Response(500), 503, "AI_UPSTREAM_ERROR"),
        (httpx.Response(200, json={"candidates": []}), 503, "AI_INCOMPLETE_RESPONSE"),
        (
            httpx.Response(200, json={"candidates": [{"finishReason": "MAX_TOKENS"}]}),
            503,
            "AI_INCOMPLETE_RESPONSE",
        ),
        (
            httpx.Response(
                200, json={"candidates": [{"content": {"parts": [{"text": ""}]}}]}
            ),
            503,
            "AI_INCOMPLETE_RESPONSE",
        ),
        (
            httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "not json"}]}}]},
            ),
            503,
            "AI_INVALID_RESPONSE",
        ),
        (
            httpx.Response(
                200,
                json={
                    "candidates": [{"content": {"parts": [{"text": '{"summary":""}'}]}}]
                },
            ),
            503,
            "AI_INVALID_RESPONSE",
        ),
        ("timeout", 504, "AI_TIMEOUT"),
        ("network", 503, "AI_UPSTREAM_ERROR"),
    ],
)
def test_provider_failures_are_distinct_and_private(
    settings, monkeypatch, caplog, reply, status, code
):
    original = httpx.AsyncClient

    def respond(request):
        if reply == "timeout":
            raise httpx.ReadTimeout("sensitive upstream detail")
        if reply == "network":
            raise httpx.ConnectError("sensitive upstream detail")
        return reply

    monkeypatch.setattr(
        ai.httpx,
        "AsyncClient",
        lambda **kwargs: original(**kwargs, transport=httpx.MockTransport(respond)),
    )
    with TestClient(
        create_app(
            replace(settings, ai_mode="gemini", gemini_api_key="private-test-key")
        ),
        headers={"Origin": settings.origin},
    ) as client:
        assert (
            client.post("/api/auth/login", json={"pin": settings.pin}).status_code
            == 200
        )
        response = client.post(
            "/api/ai/suggestions",
            json={"notes": "private-test-notes", "outcome": "ANSWERED"},
        )
        assert response.status_code == status
        assert response.json()["code"] == code
    assert code in caplog.text
    assert "private-test-key" not in caplog.text
    assert "private-test-notes" not in caplog.text
    assert "sensitive upstream detail" not in caplog.text
