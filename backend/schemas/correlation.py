"""Pydantic schemas for correlation assessment responses."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class CorrelationRecordResponse(BaseModel):
    """A single saved correlation assessment."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    report_id: int
    outcome: Literal["CORROBORATED", "UNVERIFIED", "BLIND_SPOT"]
    rationale: str
    window_start: datetime
    window_end: datetime
    timezone: str
    assessment_type: Literal["initial", "reassessment"]
    assessed_at: datetime


class CorrelationHistoryResponse(BaseModel):
    """All saved assessments associated with a report."""

    report_id: int
    assessments: list[CorrelationRecordResponse]