"""Pydantic schemas for resident reports."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from backend.config import VALID_ISSUE_TYPES, VALID_ZONES
from backend.services.timestamp_confidence import (
    assess_timestamp_confidence,
    is_too_far_in_future,
)


class ResidentReportCreate(BaseModel):
    """Data accepted when a resident submits a report."""

    zone: str
    issue_type: Literal[
        "slow_connection",
        "intermittent_connection",
        "no_signal",
        "other",
    ]
    description: str | None = Field(default=None, max_length=1000)
    occurred_at: datetime
    idempotency_key: str = Field(min_length=36, max_length=36)

    @field_validator("zone")
    @classmethod
    def validate_zone(cls, value: str) -> str:
        if value not in VALID_ZONES:
            raise ValueError("Invalid network zone.")
        return value

    @field_validator("occurred_at")
    @classmethod
    def validate_occurred_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurred_at must include a timezone.")
        # Reject, never adjust, times later than now (allowing small clock skew).
        if is_too_far_in_future(value):
            raise ValueError("occurred_at cannot be in the future.")
        return value

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, value: str) -> str:
        import uuid

        try:
            uuid.UUID(value)
        except ValueError as exc:
            raise ValueError("idempotency_key must be a valid UUID.") from exc

        return value


class ResidentReportResponse(BaseModel):
    """Public report representation returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    zone: str
    issue_type: str
    description: str | None
    occurred_at: datetime
    submitted_at: datetime

    # Derived from occurred_at and submitted_at; independent of correlation.
    @computed_field
    @property
    def timestamp_confidence(self) -> str:
        return assess_timestamp_confidence(self.occurred_at, self.submitted_at)["level"]

    @computed_field
    @property
    def submission_delay_minutes(self) -> float | None:
        return assess_timestamp_confidence(self.occurred_at, self.submitted_at)["delay_minutes"]


class ResidentReportDetail(ResidentReportResponse):
    """Report representation including its latest assessment."""

    outcome: str | None = None
    rationale: str | None = None