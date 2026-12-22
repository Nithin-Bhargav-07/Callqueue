import hmac
import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import ai
from .calls import save_call
from .config import Settings
from .database import create_database, initialize
from .errors import AppError
from .models import CallLog, Lead, as_utc, utcnow
from .ranking import priority, ranked
from .schemas import AIRequest, Login, SaveCall
from .security import (
    COOKIE,
    TTL,
    AIRateLimiter,
    LoginLimiter,
    authenticated,
    issue,
    require_auth,
    require_origin,
)

log = logging.getLogger(__name__)


def serialize(obj, fields):
    return {
        field: as_utc(value).isoformat()
        if hasattr(value := getattr(obj, field), "tzinfo")
        else value
        for field in fields
    }


LEAD_FIELDS = (
    "id",
    "name",
    "masked_phone",
    "loan_amount",
    "source",
    "status",
    "interest_level",
    "follow_up_at",
    "do_not_contact",
    "last_contacted_at",
    "version",
    "created_at",
    "updated_at",
)
CALL_FIELDS = (
    "id",
    "outcome",
    "raw_notes",
    "confirmed_summary",
    "confirmed_interest",
    "confirmed_action",
    "follow_up_at",
    "do_not_contact",
    "created_at",
)


def create_app(settings=None):
    settings = settings or Settings.from_env()
    settings.validate()
    engine, sessions = create_database(settings.database_url)

    @asynccontextmanager
    async def lifespan(app):
        initialize(engine, sessions)
        yield
        engine.dispose()

    app = FastAPI(
        title="Callqueue API",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings, app.state.sessions = settings, sessions
    limiter = LoginLimiter()
    ai_limiter = AIRateLimiter()

    @app.middleware("http")
    async def headers(request: Request, call_next):
        if request.url.path.startswith("/api/") and request.method == "POST":
            try:
                if int(request.headers.get("content-length", "0")) > 16384:
                    return JSONResponse(
                        {
                            "code": "REQUEST_TOO_LARGE",
                            "message": "Request is too large.",
                        },
                        413,
                    )
            except ValueError:
                return JSONResponse(
                    {"code": "INVALID_REQUEST", "message": "Invalid request."}, 400
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(AppError)
    async def app_error(_request, error):
        return JSONResponse(
            {"code": error.code, "message": error.message}, error.status
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, _error):
        return JSONResponse(
            {
                "code": "INVALID_INPUT",
                "message": "Check required fields and input values.",
            },
            422,
        )

    @app.exception_handler(SQLAlchemyError)
    async def db_error(_request, error):
        log.warning("Database operation failed: %s", type(error).__name__)
        return JSONResponse(
            {
                "code": "DATABASE_UNAVAILABLE",
                "message": "Could not save or load data. Please retry.",
            },
            503,
        )

    def db():
        with sessions() as session:
            yield session

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/auth/login", dependencies=[Depends(require_origin)])
    def login(data: Login, request: Request, response: Response):
        limiter.check(
            request.client.host if request.client else "unknown",
            hmac.compare_digest(data.pin.encode(), settings.pin.encode()),
        )
        response.set_cookie(
            COOKIE,
            issue(settings.session_secret),
            httponly=True,
            secure=settings.secure_cookie,
            samesite="strict",
            max_age=TTL,
            path="/",
        )
        return {"authenticated": True}

    @app.post("/api/auth/logout", dependencies=[Depends(require_origin)])
    def logout(response: Response):
        response.delete_cookie(
            COOKIE,
            path="/",
            secure=settings.secure_cookie,
            httponly=True,
            samesite="strict",
        )
        return {"authenticated": False}

    @app.get("/api/auth/session")
    def session(request: Request):
        return {
            "authenticated": authenticated(request),
            "ai_mode": settings.ai_mode if authenticated(request) else None,
        }

    @app.get("/api/leads", dependencies=[Depends(require_auth)])
    def leads(database: Annotated[Session, Depends(db)]):
        now = utcnow()
        records = database.scalars(select(Lead)).all()
        ranks = ranked(records, now)
        result = []
        for lead in records:
            rank, reason = ranks.get(lead.id, (None, priority(lead, now)[1]))
            result.append(
                {
                    **serialize(lead, LEAD_FIELDS),
                    "rank": rank,
                    "priority_reason": reason,
                }
            )
        result.sort(
            key=lambda item: (item["rank"] is None, item["rank"] or 999, item["name"])
        )
        return {"leads": result, "server_time": now.isoformat()}

    @app.get("/api/leads/{lead_id}/calls", dependencies=[Depends(require_auth)])
    def history(lead_id: str, database: Annotated[Session, Depends(db)]):
        if not database.get(Lead, lead_id):
            raise AppError(404, "LEAD_NOT_FOUND", "Lead not found.")
        rows = database.scalars(
            select(CallLog)
            .where(CallLog.lead_id == lead_id)
            .order_by(CallLog.created_at.desc(), CallLog.id.desc())
        ).all()
        return {"calls": [serialize(item, CALL_FIELDS) for item in rows]}

    @app.post(
        "/api/leads/{lead_id}/calls",
        status_code=201,
        dependencies=[Depends(require_auth), Depends(require_origin)],
    )
    def save(lead_id: str, data: SaveCall, database: Annotated[Session, Depends(db)]):
        return save_call(database, lead_id, data)

    @app.post(
        "/api/ai/suggestions",
        dependencies=[Depends(require_auth), Depends(require_origin)],
    )
    async def suggestions(data: AIRequest):
        if settings.ai_mode == "gemini":
            ai_limiter.check()
        return await ai.generate(settings, data, utcnow())

    if settings.static_dir.is_dir():
        assets = settings.static_dir / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")

        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(
                settings.static_dir / "index.html",
                headers={"Cache-Control": "no-store"},
            )

    return app
