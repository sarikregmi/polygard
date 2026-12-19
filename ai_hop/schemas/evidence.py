from datetime import datetime, timezone
from typing import Literal, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator


EvidenceType = Literal[
    "drug_label_dosage",
    "drug_label_interaction_text",
    "drug_label_warning",
    "drug_label_contraindication",
    "drug_label_boxed_warning",
]


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["DailyMed", "openFDA"]
    subject_medication: str
    url: str
    description: str = Field(..., min_length=1, max_length=5000)
    identifier: Optional[str] = None
    evidence_type: EvidenceType
    retrieved_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @field_validator("url")
    @classmethod
    def validate_source_url(cls, value: str, info) -> str:
        parsed = urlparse(value)
        if parsed.scheme != "https":
            raise ValueError("Evidence URL must use HTTPS")

        source = info.data.get("source")
        allowed_hosts = {
            "DailyMed": "dailymed.nlm.nih.gov",
            "openFDA": "api.fda.gov",
        }
        if source and parsed.hostname != allowed_hosts[source]:
            raise ValueError("Evidence URL host does not match its source")
        return value

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str) -> str:
        description = value.strip()
        if not description:
            raise ValueError("Evidence description must not be blank")
        return description
