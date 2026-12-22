from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

Interest = Literal["HOT", "WARM", "COLD"]
Outcome = Literal["ANSWERED", "NO_ANSWER", "CALL_BACK", "NOT_INTERESTED"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Login(Input):
    pin: str = Field(min_length=1, max_length=64)


class SaveCall(Input):
    request_id: UUID
    version: int = Field(ge=1)
    outcome: Outcome
    raw_notes: str = Field(max_length=2000)
    confirmed_summary: str | None = Field(default=None, max_length=240)
    confirmed_interest: Interest | None = None
    confirmed_action: str | None = Field(default=None, max_length=240)
    follow_up_at: datetime | None = None
    do_not_contact: bool = False

    @field_validator("follow_up_at")
    @classmethod
    def aware_date(cls, value):
        if value is not None and value.utcoffset() is None:
            raise ValueError("Follow-up time must include timezone")
        return value


class AIRequest(Input):
    notes: str = Field(min_length=1, max_length=2000)
    outcome: Outcome
    simulate_failure: bool = False


class Suggestion(Input):
    summary: str = Field(min_length=1, max_length=240)
    interest_level: Interest | None = None
    suggested_action: str | None = Field(default=None, max_length=240)

    @field_validator("summary", mode="before")
    @classmethod
    def one_line(cls, value):
        return " ".join(value.split()) if isinstance(value, str) else value

    # Gemini extracts verbatim evidence, not a freely invented timestamp.
    follow_up_evidence: str | None = Field(default=None, max_length=160)
