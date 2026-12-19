from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MedicationStatus(str, Enum):
    """Describes how the medication relates to the patient."""

    CURRENT = "current"
    PRESCRIBED = "prescribed"
    PREVIOUS = "previous"
    RECOMMENDED_CHANGE = "recommended_change"
    UNCERTAIN = "uncertain"


class MedicationInput(BaseModel):
    """One medication entry supplied by structured input or extraction."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    active_ingredient: Optional[str] = None
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    route: Optional[str] = None
    status: MedicationStatus = MedicationStatus.UNCERTAIN
    start_date: Optional[str] = None
    stop_date: Optional[str] = None

    @field_validator("name", "active_ingredient", "dosage", "frequency", "route")
    @classmethod
    def trim_optional_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed or None

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Medication name must not be blank")
        return value.strip()
