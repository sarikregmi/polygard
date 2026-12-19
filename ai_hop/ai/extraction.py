from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from schemas.medication import MedicationInput
from schemas.report import ExtractionFinding


class ExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    age: Optional[int] = Field(default=None, ge=0, le=120)
    medications: list[MedicationInput] = Field(default_factory=list)
    symptoms: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    lab_results: dict[str, str] = Field(default_factory=dict)
    adverse_effect_mentions: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    allergy_history_status: Literal["unknown", "none_known", "reported"] = "unknown"
    findings: list[ExtractionFinding] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_allergy_status(self):
        if self.allergies:
            if self.allergy_history_status == "none_known":
                raise ValueError(
                    "allergy_history_status cannot be none_known when allergies are listed"
                )
            if self.allergy_history_status == "unknown":
                self.allergy_history_status = "reported"
        return self


def validate_extraction_trace(result: ExtractionResult, transcript: str) -> None:
    normalized_transcript = " ".join(transcript.split())
    findings = result.findings

    expected = []
    if result.age is not None:
        expected.append(("demographic", str(result.age)))
    expected.extend(
        ("medication", medication.name)
        for medication in result.medications
    )
    expected.extend(("symptom", value) for value in result.symptoms)
    expected.extend(("allergy", value) for value in result.allergies)
    expected.extend(("condition", value) for value in result.conditions)
    expected.extend(("lab_result", name) for name in result.lab_results)
    expected.extend(
        ("adverse_effect", value)
        for value in result.adverse_effect_mentions
    )
    expected.extend(("uncertainty", value) for value in result.uncertainties)
    if result.allergy_history_status != "unknown":
        expected.append(("allergy_history", result.allergy_history_status))

    for category, value in expected:
        matching = [
            finding
            for finding in findings
            if finding.category == category
            and finding.value.casefold() == value.casefold()
        ]
        if not matching:
            raise ValueError(f"Extracted {category} is missing trace evidence")
        if not any(
            " ".join(finding.source_quote.split())
            in normalized_transcript
            for finding in matching
        ):
            raise ValueError(f"Extracted {category} quote is not in the transcript")
        if category not in {"allergy_history", "uncertainty"} and not any(
            normalize_trace_text(value)
            in normalize_trace_text(finding.source_quote)
            for finding in matching
        ):
            raise ValueError(f"Extracted {category} is not supported by its quote")


def normalize_trace_text(value: str) -> str:
    return "".join(character.casefold() for character in value if character.isalnum())
