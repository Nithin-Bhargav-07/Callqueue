import hashlib
import json

from sqlalchemy import select, text

from .errors import AppError
from .models import CallLog, Lead, as_utc, utcnow


def response(log, duplicate=False):
    return {
        "call_id": log.id,
        "lead_id": log.lead_id,
        "version": log.result_version,
        "duplicate": duplicate,
    }


def save_call(db, lead_id, data):
    # BEGIN IMMEDIATE serializes writers in the optional SQLite local mode;
    # PostgreSQL locks only this lead row using SELECT FOR UPDATE.
    if db.bind.dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    try:
        lead = db.scalar(select(Lead).where(Lead.id == lead_id).with_for_update())
        if not lead:
            raise AppError(404, "LEAD_NOT_FOUND", "Lead not found.")
        payload_hash = hashlib.sha256(
            json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
        ).hexdigest()
        previous = db.scalar(
            select(CallLog).where(
                CallLog.lead_id == lead_id, CallLog.request_id == str(data.request_id)
            )
        )
        if previous:
            if previous.payload_hash != payload_hash:
                raise AppError(
                    409,
                    "REQUEST_CONFLICT",
                    "This request ID was already used with different data.",
                )
            result = response(previous, True)
            db.commit()
            return result
        if lead.version != data.version:
            raise AppError(
                409,
                "LEAD_VERSION_CONFLICT",
                "Lead changed elsewhere. Review the latest record before saving.",
            )
        if lead.do_not_contact or lead.status in {"NOT_INTERESTED", "OPTED_OUT"}:
            raise AppError(409, "LEAD_EXCLUDED", "This lead must not be contacted.")
        now = utcnow()
        excluded = data.do_not_contact or data.outcome == "NOT_INTERESTED"
        followup = None if excluded else as_utc(data.follow_up_at)
        if followup and followup <= now:
            raise AppError(
                422, "FOLLOW_UP_PAST", "Choose a future follow-up date and time."
            )
        status = "OPTED_OUT" if data.do_not_contact else data.outcome
        interest = (
            "COLD" if excluded else data.confirmed_interest or lead.interest_level
        )
        lead.status, lead.interest_level = status, interest
        lead.follow_up_at, lead.do_not_contact = followup, excluded
        lead.last_contacted_at, lead.updated_at = now, now
        lead.version += 1
        log = CallLog(
            lead_id=lead.id,
            request_id=str(data.request_id),
            payload_hash=payload_hash,
            result_version=lead.version,
            outcome=data.outcome,
            raw_notes=data.raw_notes,
            confirmed_summary=data.confirmed_summary,
            confirmed_interest=interest,
            confirmed_action="Do not contact" if excluded else data.confirmed_action,
            follow_up_at=followup,
            do_not_contact=excluded,
            created_at=now,
        )
        db.add(log)
        db.flush()
        result = response(log)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
