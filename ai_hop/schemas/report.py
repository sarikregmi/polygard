from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from .evidence import EvidenceItem
from .interaction import (
    DDInterLevel,
    DDInterMedicationMapping,
    DDInterRecordEvidence,
)
from .medication import MedicationStatus
from .patient_context import PatientContextAssessment


class ExtractionFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Literal[
        "medication",
        "demographic",
        "symptom",
        "allergy",
        "allergy_history",
        "condition",
        "lab_result",
        "adverse_effect",
        "uncertainty",
    ]
    value: str = Field(..., min_length=1)
    source_quote: str = Field(..., min_length=1)
    speaker: Literal["patient", "clinician", "caregiver", "other", "unknown"]
    confidence: Literal["high", "moderate", "low"]


class MedicationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    original_name: str
    normalized_name: Optional[str] = None
    rx_cui: Optional[str] = None
    active_ingredient: Optional[str] = None
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    route: Optional[str] = None
    status: MedicationStatus
    start_date: Optional[str] = None
    stop_date: Optional[str] = None
    normalization_status: Literal[
        "exact",
        "matched_ingredient",
        "identifier_only",
        "ambiguous",
        "unmatched",
        "unavailable",
    ]
    match_type: Optional[
        Literal[
            "ingredient",
            "precise_ingredient",
            "clinical_drug",
            "branded_drug",
            "generic_pack",
            "branded_pack",
        ]
    ] = None
    match_confidence: Literal["high", "moderate", "low", "none"] = "none"
    candidate_names: list[str] = Field(default_factory=list)
    candidate_rx_cuis: list[str] = Field(default_factory=list)


class PotentialRisk(BaseModel):
    model_config = ConfigDict(extra="forbid")

    risk_type: Literal[
        "duplicate_active_ingredient",
        "possible_allergy_name_match",
        "medication_status_review",
        "drug_label_warning",
        "ddinter_listed_pair",
    ]
    medications: list[str] = Field(default_factory=list)
    possible_effect: str
    severity: Literal["unknown"] = "unknown"
    evidence: list[EvidenceItem] = Field(default_factory=list)
    ddinter_records: list[DDInterRecordEvidence] = Field(default_factory=list)
    ddinter_levels: list[DDInterLevel] = Field(default_factory=list)
    ddinter_level_conflict: bool = False
    ddinter_ingredient_id: str | None = None
    patient_specific_factors: list[str] = Field(default_factory=list)
    confidence: Literal["limited"] = "limited"
    recommended_review: str
    missing_information: list[str] = Field(default_factory=list)


class RiskReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["completed_with_limitations"] = "completed_with_limitations"
    extraction_status: Literal[
        "not_requested", "completed", "not_configured", "failed"
    ] = "not_requested"
    normalization_status: Literal[
        "not_requested", "completed", "completed_with_unmatched", "partial", "unavailable"
    ] = "not_requested"
    evidence_retrieval_status: Literal[
        "not_requested", "completed", "partial", "unavailable"
    ] = "not_requested"
    interaction_check_status: Literal[
        "not_requested", "completed", "incomplete", "unavailable"
    ] = "unavailable"
    interaction_pair_count: int = Field(default=0, ge=0)
    interaction_findings_count: int = Field(default=0, ge=0)
    ddinter_medication_mappings: list[DDInterMedicationMapping] = Field(
        default_factory=list
    )
    dosage_reference_evidence: list[EvidenceItem] = Field(default_factory=list)
    risk_assessment_status: Literal[
        "potential_risks_identified", "insufficient_evidence", "not_assessed"
    ] = "insufficient_evidence"
    patient_context_assessments: list[PatientContextAssessment] = Field(
        default_factory=list
    )
    clinical_validation_status: Literal["incomplete"] = "incomplete"
    clinical_validation_note: str = (
        "No independent pharmacist or physician validation has been completed."
    )
    medication_summary: list[MedicationSummary] = Field(default_factory=list)
    potential_risks: list[PotentialRisk] = Field(default_factory=list)
    extraction_findings: list[ExtractionFinding] = Field(default_factory=list)
    transcription_uncertainties: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    evidence_sources_used: list[Literal["DailyMed", "openFDA"]] = Field(
        default_factory=list
    )
    evidence_source_status: dict[
        str,
        Literal[
            "success",
            "partial",
            "unavailable",
            "no_match",
            "not_requested",
            "not_integrated",
        ],
    ] = Field(default_factory=dict)
    processing_warnings: list[str] = Field(default_factory=list)
    allergy_history_status: Literal["unknown", "none_known", "reported"] = "unknown"
    requires_doctor_review: bool = True
    disclaimer: str = (
        "Clinical decision-support prototype. Results require review by a "
        "qualified healthcare professional. This system does not diagnose "
        "or prescribe."
    )
