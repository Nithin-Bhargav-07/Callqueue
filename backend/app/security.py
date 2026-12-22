import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request

from .errors import AppError

COOKIE = "callqueue_session"
TTL = 8 * 60 * 60


def signature(secret, value):
    return hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()


def issue(secret):
    value = f"{int(time.time()) + TTL}.{secrets.token_urlsafe(18)}"
    return f"{value}.{signature(secret, value)}"


def authenticated(request: Request):
    token = request.cookies.get(COOKIE, "")
    try:
        expiry, nonce, digest = token.split(".")
        return int(expiry) > time.time() and hmac.compare_digest(
            digest,
            signature(request.app.state.settings.session_secret, f"{expiry}.{nonce}"),
        )
    except (ValueError, TypeError):
        return False


def require_auth(request: Request):
    if not authenticated(request):
        raise AppError(401, "AUTH_REQUIRED", "Enter your PIN to continue.")


def require_origin(request: Request):
    expected = request.app.state.settings.origin or str(request.base_url).rstrip("/")
    if request.headers.get("origin") != expected:
        raise AppError(403, "INVALID_ORIGIN", "Request origin is not allowed.")


class LoginLimiter:
    """Bounded in-memory failure throttling for one hosted instance."""

    def __init__(self):
        self.attempts = defaultdict(deque)
        self.lock = Lock()

    def check(self, address, correct):
        now = time.monotonic()
        with self.lock:
            for key in list(self.attempts):
                queue = self.attempts[key]
                while queue and queue[0] <= now - 60:
                    queue.popleft()
                if not queue:
                    del self.attempts[key]
            if address not in self.attempts and len(self.attempts) >= 1000:
                raise AppError(429, "LOGIN_THROTTLED", "Try again shortly.")
            queue = self.attempts[address]
            if len(queue) >= 5:
                raise AppError(
                    429, "LOGIN_THROTTLED", "Too many attempts. Try again in a minute."
                )
            if correct:
                self.attempts.pop(address, None)
            else:
                queue.append(now)
                raise AppError(401, "INVALID_PIN", "That PIN is incorrect.")


class AIRateLimiter:
    """Bound upstream requests across authenticated callers on one instance."""

    def __init__(self):
        self.attempts = deque()
        self.lock = Lock()

    def check(self):
        now = time.monotonic()
        with self.lock:
            while self.attempts and self.attempts[0] <= now - 60:
                self.attempts.popleft()
            if len(self.attempts) >= 20:
                raise AppError(
                    429,
                    "AI_LOCAL_RATE_LIMIT",
                    "Too many AI requests. Try again in a minute or save manually.",
                )
            self.attempts.append(now)
