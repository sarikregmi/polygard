from ai.interaction_analysis import analyze_risks
from ai.medication_normalizer import NormalizedMedication
from ai.report_generator import generate_report
from app import find_medication_conflicts, merge_lab_results
from schemas.evidence import EvidenceItem


def test_duplicate_active_ingredient_is_flagged():
    medications = [
        NormalizedMedication(
            original_name="Brand A",
            normalized_name="Ingredient X",
            active_ingredient="ingredient x",
            status="current",
            normalization_status="exact",
        ),
        NormalizedMedication(
            original_name="Brand B",
            normalized_name="Ingredient X",
            active_ingredient="ingredient x",
            status="current",
            normalization_status="exact",
        ),
    ]

    risks = analyze_risks(medications, {"allergies": [], "conditions": []}, [])

    assert any(risk.risk_type == "duplicate_active_ingredient" for risk in risks)


def test_report_is_json_compatible():
    report = generate_report(
        normalized_medications=[],
        risks=[],
        uncertainties=["Text was ambiguous"],
        missing_information=["Age"],
        sources_used=[],
    )

    assert report["status"] == "completed_with_limitations"
    assert report["requires_doctor_review"] is True
    assert report["transcription_uncertainties"] == ["Text was ambiguous"]


def test_report_keeps_dosage_label_reference_separate_from_risks():
    reference = EvidenceItem(
        source="DailyMed",
        subject_medication="medicine a",
        url="https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=abc",
        description="Dosage and Administration: product label reference.",
        identifier="abc",
        evidence_type="drug_label_dosage",
    )

    report = generate_report(
        normalized_medications=[],
        risks=[],
        uncertainties=[],
        missing_information=[],
        sources_used=["DailyMed"],
        dosage_reference_evidence=[reference],
    )

    assert report["dosage_reference_evidence"][0]["evidence_type"] == (
        "drug_label_dosage"
    )
    assert report["potential_risks"] == []


def test_empty_findings_are_marked_insufficient_not_safe():
    report = generate_report(
        normalized_medications=[],
        risks=[],
        uncertainties=[],
        missing_information=[],
        sources_used=[],
        has_current_medications=True,
        evidence_retrieval_status="unavailable",
    )

    assert report["risk_assessment_status"] == "insufficient_evidence"
    assert report["interaction_check_status"] == "unavailable"
    assert report["potential_risks"] == []


def test_structured_and_transcript_medication_conflicts_are_reported():
    conflicts = find_medication_conflicts(
        [{"name": "Medicine A", "dosage": "5 mg", "status": "current"}],
        [{"name": "Medicine A", "dosage": "10 mg", "status": "current"}],
    )

    assert len(conflicts) == 1
    assert "both records were retained" in conflicts[0]


def test_conflicting_lab_result_keeps_structured_value():
    uncertainties = []

    merged = merge_lab_results(
        {"creatinine": "1.0 mg/dL"},
        {"creatinine": "2.0 mg/dL"},
        uncertainties,
    )

    assert merged == {"creatinine": "1.0 mg/dL"}
    assert "conflict" in uncertainties[0]
