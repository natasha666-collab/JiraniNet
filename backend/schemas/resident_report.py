"""Pydantic schemas for resident reports."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.config import VALID_ISSUE_TYPES, VALID_ZONES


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


class ResidentReportDetail(ResidentReportResponse):
    """Report representation including its latest assessment."""

    outcome: str | None = None
    rationale: str | None = None