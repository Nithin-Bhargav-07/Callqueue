from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow():
    return datetime.now(UTC)


def as_utc(value):
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def uid():
    return str(uuid4())


class Base(DeclarativeBase):
    pass


class Lead(Base):
    __tablename__ = "leads"
    __table_args__ = (
        CheckConstraint("loan_amount >= 0"),
        CheckConstraint(
            "status IN ('NEW','ANSWERED','NO_ANSWER','CALL_BACK','NOT_INTERESTED','OPTED_OUT')"
        ),
        CheckConstraint(
            "interest_level IS NULL OR interest_level IN ('HOT','WARM','COLD')"
        ),
        CheckConstraint("version >= 1"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(100))
    masked_phone: Mapped[str] = mapped_column(String(20))
    loan_amount: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(20), default="NEW")
    interest_level: Mapped[str | None] = mapped_column(String(10), nullable=True)
    follow_up_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    do_not_contact: Mapped[bool] = mapped_column(Boolean, default=False)
    last_contacted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class CallLog(Base):
    __tablename__ = "call_logs"
    __table_args__ = (
        UniqueConstraint("lead_id", "request_id", name="uq_call_request"),
        CheckConstraint(
            "outcome IN ('ANSWERED','NO_ANSWER','CALL_BACK','NOT_INTERESTED')"
        ),
        CheckConstraint(
            "confirmed_interest IS NULL OR confirmed_interest IN ('HOT','WARM','COLD')"
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id"), index=True)
    request_id: Mapped[str] = mapped_column(String(36))
    payload_hash: Mapped[str] = mapped_column(String(64))
    result_version: Mapped[int] = mapped_column(Integer)
    outcome: Mapped[str] = mapped_column(String(20))
    raw_notes: Mapped[str] = mapped_column(Text)
    confirmed_summary: Mapped[str | None] = mapped_column(String(240), nullable=True)
    confirmed_interest: Mapped[str | None] = mapped_column(String(10), nullable=True)
    confirmed_action: Mapped[str | None] = mapped_column(String(240), nullable=True)
    follow_up_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    do_not_contact: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
