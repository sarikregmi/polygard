import json
from typing import Any

from pydantic import ValidationError

import config  # noqa: F401 - loads the local .env file
from ai.ddinter_database import (
    DDINTER_DOWNLOAD_BASE_URL,
    DDInterDatabaseError,
)
from ai.extraction import ExtractionResult
from ai.interaction_checker import InteractionCheckResult, check_interactions
from ai.interaction_analysis import analyze_risks
from ai.llm_client import extract_with_llm
from ai.medication_normalizer import NormalizedMedication, normalize_medications
from ai.patient_context import assess_patient_context
from ai.report_generator import generate_report
from ai.retrieval import retrieve_evidence
from schemas.evidence import EvidenceItem
from schemas.interaction import DDInterMedicationMapping
from schemas.patient import PatientInput
from schemas.report import PotentialRisk


def analyze_patient(patient_data: dict[str, Any]) -> dict[str, Any]:
    """
    Runs the polypharmacy assessment pipeline.

    This function returns JSON-compatible data for backend integration. It
    requires review by a qualified healthcare professional and does not
    diagnose or prescribe.
    """
    if not isinstance(patient_data, dict):
        raise TypeError("patient_data must be a dictionary")

    try:
        patient = PatientInput.model_validate(patient_data)
    except ValidationError as exc:
        return {
            "status": "invalid_input",
            "errors": exc.errors(include_url=False, include_input=False),
            "requires_doctor_review": True,
        }

    uncertainties = []
    processing_warnings = []
    medications = [med.model_dump(mode="json") for med in patient.medications]
    extracted_findings = []
    extraction_status = "not_requested"

    if patient.transcript:
        extracted, llm_uncertainties = extract_with_llm(
            patient.transcript,
            ExtractionResult,
        )
        uncertainties.extend(llm_uncertainties)

        if extracted is not None:
            extraction_status = "completed"
            extracted_findings = extracted.findings
            structured_medications = medications.copy()
            uncertainties.extend(
                find_medication_conflicts(
                    structured_medications,
                    [
                        med.model_dump(mode="json")
                        for med in extracted.medications
                    ],
                )
            )
            medications.extend(
                med.model_dump(mode="json")
                for med in extracted.medications
            )

            merged_allergies = merge_unique(
                patient.allergies,
                extracted.allergies,
            )
            allergy_history_status = merge_allergy_status(
                patient.allergy_history_status,
                extracted.allergy_history_status,
                merged_allergies,
                uncertainties,
            )
            patient_age = patient.age
            if extracted.age is not None:
                if patient_age is None:
                    patient_age = extracted.age
                elif patient_age != extracted.age:
                    uncertainties.append(
                        "Structured and transcript ages conflict; the structured "
                        "age was retained."
                    )
            merged_labs = merge_lab_results(
                patient.lab_results,
                extracted.lab_results,
                uncertainties,
            )
            patient = patient.model_copy(
                update={
                    "age": patient_age,
                    "symptoms": merge_unique(patient.symptoms, extracted.symptoms),
                    "allergies": merged_allergies,
                    "allergy_history_status": allergy_history_status,
                    "conditions": merge_unique(
                        patient.conditions,
                        extracted.conditions,
                    ),
                    "lab_results": merged_labs,
                }
            )
            uncertainties.extend(extracted.uncertainties)
            uncertainties.extend(
                f"Possible adverse effect mentioned: {effect}"
                for effect in extracted.adverse_effect_mentions
            )
        else:
            extraction_status = (
                "not_configured"
                if any("not configured" in item.lower() for item in llm_uncertainties)
                else "failed"
            )

    medications = deduplicate_medications(medications)
    normalized = normalize_medications(medications)

    evidence = retrieve_evidence(normalized)
    processing_warnings.extend(evidence["errors"])
    risks = analyze_risks(
        normalized_medications=normalized,
        patient_data=patient.model_dump(mode="json"),
        evidence_items=evidence["evidence"],
    )
    interaction_pair_count = 0
    interaction_findings_count = 0
    ddinter_medication_mappings = []
    interaction_check_status = "unavailable"
    try:
        interaction_result = check_interactions(normalized)
    except DDInterDatabaseError as exc:
        processing_warnings.append(f"DDInter interaction check unavailable: {exc}")
    else:
        interaction_check_status = interaction_result.status
        interaction_pair_count = interaction_result.checked_pair_count
        interaction_findings_count = len(interaction_result.findings)
        ddinter_medication_mappings = [
            DDInterMedicationMapping(
                original_name=mapping.medication.original_name,
                active_ingredient=mapping.medication.active_ingredient,
                status=mapping.status,
                ddinter_id=mapping.ddinter_id,
                ddinter_name=mapping.ddinter_name,
                candidate_ids=list(mapping.candidate_ids),
                match_method=mapping.match_method,
                reason=mapping.reason,
            )
            for mapping in interaction_result.mappings
        ]
        risks.extend(build_ddinter_risks(interaction_result, risks))
        if interaction_result.status != "not_requested":
            processing_warnings.append(
                "DDInter 2.0 is incomplete; an unlisted pair must not be "
                "interpreted as evidence that no interaction exists."
            )
        for mapping in interaction_result.unmapped_medications:
            processing_warnings.append(
                f"DDInter matching was {mapping.status} for "
                f"{mapping.medication.original_name}: {mapping.reason}."
            )

    missing_information = collect_missing_information(patient, normalized)
    dosage_reference_evidence = [
        EvidenceItem.model_validate(item)
        for item in evidence["evidence"]
        if item.get("evidence_type") == "drug_label_dosage"
    ]
    patient_context_assessments = assess_patient_context(patient, normalized)
    missing_information.extend(
        item
        for assessment in patient_context_assessments
        for item in assessment.missing_information
    )
    normalization_status = get_normalization_status(normalized)

    return generate_report(
        normalized_medications=normalized,
        risks=risks,
        uncertainties=uncertainties,
        missing_information=missing_information,
        sources_used=evidence["sources_used"],
        extraction_status=extraction_status,
        normalization_status=normalization_status,
        evidence_retrieval_status=evidence["status"],
        evidence_source_status=evidence["source_status"],
        processing_warnings=processing_warnings,
        extraction_findings=extracted_findings,
        allergy_history_status=patient.allergy_history_status,
        has_current_medications=any(
            medication.status == "current"
            for medication in normalized
        ),
        interaction_check_status=interaction_check_status,
        interaction_pair_count=interaction_pair_count,
        interaction_findings_count=interaction_findings_count,
        ddinter_medication_mappings=ddinter_medication_mappings,
        patient_context_assessments=patient_context_assessments,
        dosage_reference_evidence=dosage_reference_evidence,
    )


def check_local_interactions(medications: list[dict[str, Any]]) -> dict[str, Any]:
    """Check saved medicine names against local DDInter data without network calls."""
    local_medications = [
        NormalizedMedication(
            original_name=medication["name"],
            active_ingredient=(
                medication.get("active_ingredient") or medication["name"]
            ),
            dosage=medication.get("dosage"),
            frequency=medication.get("frequency"),
            route=medication.get("route"),
            status="current",
            normalization_status="local_name_only",
        )
        for medication in medications
    ]

    try:
        result = check_interactions(local_medications)
    except DDInterDatabaseError as exc:
        return {
            "status": "completed_with_limitations",
            "interaction_check_status": "unavailable",
            "interaction_pair_count": 0,
            "interaction_findings_count": 0,
            "ddinter_medication_mappings": [],
            "potential_risks": [],
            "processing_warnings": [f"Local DDInter check unavailable: {exc}"],
            "missing_information": [],
        }

    mappings = [
        DDInterMedicationMapping(
            original_name=mapping.medication.original_name,
            active_ingredient=mapping.medication.active_ingredient,
            status=mapping.status,
            ddinter_id=mapping.ddinter_id,
            ddinter_name=mapping.ddinter_name,
            candidate_ids=list(mapping.candidate_ids),
            match_method=mapping.match_method,
            reason=mapping.reason,
        )
        for mapping in result.mappings
    ]
    warnings = []
    if result.status != "not_requested":
        warnings.append(
            "DDInter 2.0 is incomplete; an unlisted pair is not evidence "
            "that no interaction exists."
        )
        if result.unmapped_medications:
            warnings.append(
                "This automatic check matches saved names against local "
                "DDInter data only; unmatched or branded names may be missed."
            )
        warnings.extend(
            f"DDInter could not match {mapping.medication.original_name}."
            for mapping in result.unmapped_medications
        )

    return {
        "status": "completed_with_limitations",
        "interaction_check_status": result.status,
        "interaction_pair_count": result.checked_pair_count,
        "interaction_findings_count": len(result.findings),
        "ddinter_medication_mappings": [
            mapping.model_dump(mode="json")
            for mapping in mappings
        ],
        "potential_risks": [
            risk.model_dump(mode="json")
            for risk in build_ddinter_risks(result)
        ],
        "processing_warnings": warnings,
        "missing_information": [],
    }


def build_ddinter_risks(
    result: InteractionCheckResult,
    existing_risks: list[PotentialRisk] | None = None,
) -> list[PotentialRisk]:
    risks = []
    existing_duplicate_groups = {
        frozenset(risk.medications)
        for risk in existing_risks or []
        if risk.risk_type == "duplicate_active_ingredient"
    }
    for duplicate in result.duplicate_ingredients:
        medication_names = sorted(
            {medication.original_name for medication in duplicate.medications}
        )
        if frozenset(medication_names) in existing_duplicate_groups:
            continue
        risks.append(
            PotentialRisk(
                risk_type="duplicate_active_ingredient",
                medications=medication_names,
                possible_effect=(
                    "These current medication entries map to the same DDInter "
                    f"ingredient ID ({duplicate.ddinter_id}, "
                    f"{duplicate.ddinter_name}). Confirm whether they are "
                    "duplicate products or an intended combination."
                ),
                severity="unknown",
                ddinter_ingredient_id=duplicate.ddinter_id,
                recommended_review=(
                    "Verify both product ingredients and the intended total dose "
                    "with a qualified healthcare professional."
                ),
                missing_information=[
                    "Product and dosage-form confirmation",
                    "Intended total dose and schedule",
                ],
            )
        )

    for finding in result.findings:
        levels = list(finding.levels)
        level_text = ", ".join(levels)
        possible_effect = (
            "DDInter 2.0 lists this medication pair at level(s): "
            f"{level_text}. The downloaded table does not provide a clinical "
            "mechanism or management recommendation, and this listing does not "
            "confirm applicability to the patient."
        )
        if finding.has_conflicting_levels:
            possible_effect += (
                " Source rows report different levels; preserve and review each "
                "source record rather than selecting one."
            )
        records = [
            {
                "source_url": (
                    f"{DDINTER_DOWNLOAD_BASE_URL}{record.source_file}"
                ),
                "source_file": record.source_file,
                "source_row": record.source_row,
                "ddinter_id_a": record.ddinter_id_a,
                "drug_a": record.drug_a,
                "ddinter_id_b": record.ddinter_id_b,
                "drug_b": record.drug_b,
                "level": record.level,
            }
            for record in finding.records
        ]
        risks.append(
            PotentialRisk(
                risk_type="ddinter_listed_pair",
                medications=[
                    finding.medication_a.original_name,
                    finding.medication_b.original_name,
                ],
                possible_effect=possible_effect,
                severity="unknown",
                ddinter_records=records,
                ddinter_levels=levels,
                ddinter_level_conflict=finding.has_conflicting_levels,
                recommended_review=(
                    "Review the cited DDInter source records and assess the "
                    "specific products, doses, and patient context with a "
                    "qualified healthcare professional."
                ),
                missing_information=[
                    "Clinical context and exact product details",
                    "Interaction mechanism and management information",
                ],
            )
        )
    return risks


def merge_unique(existing: list[str], additions: list[str]) -> list[str]:
    return list(dict.fromkeys([*existing, *additions]))


def merge_lab_results(
    existing: dict[str, str],
    additions: dict[str, str],
    uncertainties: list[str] | None = None,
) -> dict[str, str]:
    merged = dict(existing)
    for name, value in additions.items():
        if name in merged and merged[name].casefold() != value.casefold():
            if uncertainties is not None:
                uncertainties.append(
                    f"Structured and transcript lab results conflict for {name}; "
                    "the structured value was retained."
                )
            continue
        merged[name] = value
    return merged


def deduplicate_medications(medications: list[dict]) -> list[dict]:
    unique = {}
    for medication in medications:
        key = (
            medication["name"].strip().lower(),
            medication.get("active_ingredient"),
            medication.get("dosage"),
            medication.get("frequency"),
            medication.get("route"),
            medication.get("status", "uncertain"),
            medication.get("start_date"),
            medication.get("stop_date"),
        )
        unique.setdefault(key, medication)
    return list(unique.values())


def find_medication_conflicts(
    structured: list[dict],
    extracted: list[dict],
) -> list[str]:
    uncertainties = []
    existing_by_name: dict[str, list[dict]] = {}
    for medication in structured:
        key = medication["name"].casefold().strip()
        existing_by_name.setdefault(key, []).append(medication)

    compared_fields = (
        "active_ingredient",
        "dosage",
        "frequency",
        "route",
        "status",
        "start_date",
        "stop_date",
    )
    for extracted_medication in extracted:
        key = extracted_medication["name"].casefold().strip()
        for structured_medication in existing_by_name.get(key, []):
            conflicts = [
                field
                for field in compared_fields
                if structured_medication.get(field)
                and extracted_medication.get(field)
                and str(structured_medication[field]).casefold()
                != str(extracted_medication[field]).casefold()
            ]
            if conflicts:
                uncertainties.append(
                    f"Structured and transcript medication information conflicts "
                    f"for {extracted_medication['name']} ({', '.join(conflicts)}); "
                    "both records were retained for review."
                )
    return uncertainties


def merge_allergy_status(
    structured_status: str,
    extracted_status: str,
    allergies: list[str],
    uncertainties: list[str],
) -> str:
    if structured_status == "unknown":
        return "reported" if allergies else extracted_status
    if extracted_status == "unknown" or structured_status == extracted_status:
        return structured_status
    if allergies:
        uncertainties.append(
            "Structured and transcript allergy-history statuses conflict; "
            "listed allergies were retained for professional review."
        )
        return "reported"
    uncertainties.append(
        "Structured and transcript allergy-history statuses conflict; "
        "allergy history remains unknown."
    )
    return "unknown"


def get_normalization_status(normalized_medications: list) -> str:
    if not normalized_medications:
        return "not_requested"
    statuses = {
        medication.normalization_status
        for medication in normalized_medications
    }
    if statuses == {"unavailable"}:
        return "unavailable"
    if statuses.intersection({"ambiguous", "unmatched", "unavailable"}):
        return "completed_with_unmatched"
    if "identifier_only" in statuses:
        return "partial"
    return "completed"


def collect_missing_information(
    patient: PatientInput,
    normalized_medications: list,
) -> list[str]:
    missing = []

    if patient.age is None:
        missing.append("Patient age")
    if not patient.conditions:
        missing.append("Relevant medical conditions")
    if not patient.allergies:
        if patient.allergy_history_status == "unknown":
            missing.append("Allergy history is unknown")
    if not patient.lab_results:
        missing.append("Relevant laboratory results")
    if not any(
        medication.status == "current"
        for medication in normalized_medications
    ):
        missing.append("Confirmed current medication list")

    for medication in normalized_medications:
        if not medication.active_ingredient:
            missing.append(
                f"Confirmed active ingredient for {medication.original_name}"
            )
        if not medication.dosage:
            missing.append(f"Dosage for {medication.original_name}")
        if not medication.frequency:
            missing.append(f"Frequency for {medication.original_name}")
        if not medication.route:
            missing.append(f"Route for {medication.original_name}")
        if medication.normalization_status in {
            "unmatched",
            "unavailable",
            "ambiguous",
        }:
            missing.append(
                f"Reliable medication identifier for {medication.original_name}"
            )

    return missing


if __name__ == "__main__":
    demo_patient = {
        "age": 72,
        "conditions": ["atrial fibrillation"],
        "allergies": ["penicillin"],
        "medications": [
            {
                "name": "warfarin",
                "dosage": "5 mg",
                "frequency": "once daily",
                "route": "oral",
                "status": "current",
            },
            {
                "name": "aspirin",
                "dosage": "81 mg",
                "frequency": "once daily",
                "route": "oral",
                "status": "current",
            },
        ],
        "lab_results": {"INR": "2.5"},
    }
    print(json.dumps(analyze_patient(demo_patient), indent=2))
