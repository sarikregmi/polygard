from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .medication import MedicationInput


class PatientInput(BaseModel):
    """Validated input contract for the polypharmacy assessment pipeline."""

    model_config = ConfigDict(extra="forbid")

    transcript: Optional[str] = None
    medications: list[MedicationInput] = Field(default_factory=list)
    age: Optional[int] = Field(default=None, ge=0, le=120)
    weight_kg: Optional[float] = Field(default=None, gt=0, le=500)
    sex: Optional[str] = None
    pregnancy_status: Literal[
        "unknown",
        "not_pregnant",
        "possibly_pregnant",
        "pregnant",
    ] = "unknown"
    breastfeeding_status: Literal[
        "unknown",
        "not_breastfeeding",
        "breastfeeding",
    ] = "unknown"
    conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    allergy_history_status: Literal["unknown", "none_known", "reported"] = "unknown"
    symptoms: list[str] = Field(default_factory=list)
    lab_results: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_allergy_history(self):
        if self.allergies:
            if self.allergy_history_status == "none_known":
                raise ValueError(
                    "allergy_history_status cannot be none_known when allergies are listed"
                )
            if self.allergy_history_status == "unknown":
                self.allergy_history_status = "reported"
        return self

    @field_validator("transcript")
    @classmethod
    def transcript_must_not_be_blank(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed or None

    @field_validator("sex")
    @classmethod
    def trim_sex(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed or None

    @field_validator("conditions", "allergies", "symptoms")
    @classmethod
    def clean_text_lists(cls, values: list[str]) -> list[str]:
        cleaned = []
        for value in values:
            trimmed = value.strip()
            if trimmed:
                cleaned.append(trimmed)
        return cleaned

    @field_validator("lab_results")
    @classmethod
    def clean_lab_results(cls, values: dict[str, str]) -> dict[str, str]:
        cleaned = {}
        for name, value in values.items():
            clean_name = name.strip()
            if isinstance(value, str):
                clean_value = value.strip()
            else:
                clean_value = str(value).strip()
            if clean_name and clean_value:
                cleaned[clean_name] = clean_value
        return cleaned
