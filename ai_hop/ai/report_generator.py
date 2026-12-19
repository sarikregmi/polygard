from schemas.report import (
    ExtractionFinding,
    MedicationSummary,
    PotentialRisk,
    RiskReport,
)


def generate_report(
    normalized_medications: list,
    risks: list[PotentialRisk],
    uncertainties: list[str],
    missing_information: list[str],
    sources_used: list[str],
    extraction_status: str = "not_requested",
    normalization_status: str = "not_requested",
    evidence_retrieval_status: str = "not_requested",
    evidence_source_status: dict[str, str] | None = None,
    processing_warnings: list[str] | None = None,
    extraction_findings: list[ExtractionFinding] | None = None,
    allergy_history_status: str = "unknown",
    has_current_medications: bool = False,
) -> dict:
    medication_summary = [
        MedicationSummary(
            original_name=medication.original_name,
            normalized_name=medication.normalized_name,
            rx_cui=medication.rx_cui,
            active_ingredient=medication.active_ingredient,
            dosage=medication.dosage,
            frequency=medication.frequency,
            route=medication.route,
            status=medication.status,
            start_date=medication.start_date,
            stop_date=medication.stop_date,
            normalization_status=medication.normalization_status,
            match_type=medication.match_type,
            match_confidence=medication.match_confidence,
            candidate_names=medication.candidate_names,
            candidate_rx_cuis=medication.candidate_rx_cuis,
        )
        for medication in normalized_medications
    ]

    report = RiskReport(
        extraction_status=extraction_status,
        normalization_status=normalization_status,
        evidence_retrieval_status=evidence_retrieval_status,
        interaction_check_status="unavailable",
        risk_assessment_status=(
            "potential_risks_identified"
            if risks
            else "insufficient_evidence"
            if has_current_medications
            else "not_assessed"
        ),
        medication_summary=medication_summary,
        potential_risks=risks,
        extraction_findings=extraction_findings or [],
        transcription_uncertainties=sorted(set(uncertainties)),
        missing_information=sorted(set(missing_information)),
        evidence_sources_used=sources_used,
        evidence_source_status=evidence_source_status or {},
        processing_warnings=processing_warnings or [],
        allergy_history_status=allergy_history_status,
        requires_doctor_review=True,
    )
    return report.model_dump(mode="json")
