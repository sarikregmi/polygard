from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


PatientContextDomain = Literal[
    "allergy",
    "age_weight",
    "kidney",
    "liver",
    "conditions",
    "pregnancy_lactation",
    "dosage",
]
PatientContextStatus = Literal[
    "information_missing",
    "provided_not_interpreted",
    "review_needed",
]


class PatientContextAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    domain: PatientContextDomain
    status: PatientContextStatus
    message: str
    missing_information: list[str] = Field(default_factory=list)
