from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


DDInterLevel = Literal["Minor", "Moderate", "Major", "Unknown"]
DDInterMappingStatus = Literal["matched", "unmatched", "ambiguous"]
DDInterMappingMethod = Literal["exact_name", "curated_alias"]


class DDInterMedicationMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    original_name: str
    active_ingredient: str | None = None
    status: DDInterMappingStatus
    ddinter_id: str | None = None
    ddinter_name: str | None = None
    candidate_ids: list[str] = Field(default_factory=list)
    match_method: DDInterMappingMethod | None = None
    reason: str | None = None


class DDInterRecordEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["DDInter 2.0"] = "DDInter 2.0"
    source_url: str
    source_file: str
    source_row: int = Field(..., ge=2)
    ddinter_id_a: str
    drug_a: str
    ddinter_id_b: str
    drug_b: str
    level: DDInterLevel
