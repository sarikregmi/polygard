import pytest
from pydantic import ValidationError

from ai.interaction_analysis import analyze_risks
from ai.medication_normalizer import NormalizedMedication
from ai.patient_context import assess_patient_context
from schemas.patient import PatientInput


def current_medication(
    name,
    ingredient=None,
    dosage=None,
    frequency=None,
):
    return NormalizedMedication(
        original_name=name,
        active_ingredient=ingredient,
        dosage=dosage,
        frequency=frequency,
        status="current",
        normalization_status="exact",
    )


def test_allergy_exactly_matching_active_ingredient_is_flagged():
    risks = analyze_risks(
        [current_medication("Brand product", ingredient="ingredient x")],
        {"allergies": ["Ingredient X"]},
        [],
    )

    allergy_risks = [
        risk for risk in risks if risk.risk_type == "possible_allergy_name_match"
    ]
    assert len(allergy_risks) == 1
    assert "does not establish" in allergy_risks[0].possible_effect


def test_patient_context_surfaces_provided_labs_without_interpreting_values():
    patient = PatientInput.model_validate(
        {
            "age": 70,
            "weight_kg": 68,
            "conditions": ["chronic kidney disease"],
            "allergies": ["penicillin"],
            "allergy_history_status": "reported",
            "lab_results": {"eGFR": "42", "ALT": "25"},
            "pregnancy_status": "not_pregnant",
            "breastfeeding_status": "not_breastfeeding",
        }
    )

    results = {
        item.domain: item
        for item in assess_patient_context(
            patient,
            [
                current_medication(
                    "Medicine A",
                    ingredient="ingredient a",
                    dosage="10 mg",
                    frequency="once daily",
                )
            ],
        )
    }

    assert results["kidney"].status == "provided_not_interpreted"
    assert results["liver"].status == "provided_not_interpreted"
    assert results["age_weight"].status == "provided_not_interpreted"
    assert results["dosage"].status == "provided_not_interpreted"
    assert "not interpreted" in results["kidney"].message
    assert results["pregnancy_lactation"].status == "provided_not_interpreted"


def test_unknown_pregnancy_and_labs_are_reported_as_missing_context():
    patient = PatientInput.model_validate({"age": 30})
    results = assess_patient_context(
        patient,
        [current_medication("Medicine A", ingredient="ingredient a")],
    )
    by_domain = {item.domain: item for item in results}

    assert by_domain["pregnancy_lactation"].status == "information_missing"
    assert "Pregnancy status, if relevant" in (
        by_domain["pregnancy_lactation"].missing_information
    )
    assert by_domain["kidney"].status == "information_missing"
    assert by_domain["liver"].status == "information_missing"
    assert by_domain["dosage"].status == "information_missing"


def test_reported_pregnancy_or_breastfeeding_requests_review():
    patient = PatientInput.model_validate(
        {
            "pregnancy_status": "possibly_pregnant",
        }
    )
    results = assess_patient_context(patient, [])
    pregnancy = next(
        item for item in results if item.domain == "pregnancy_lactation"
    )

    assert pregnancy.status == "review_needed"
    assert "no validated medication-specific" in pregnancy.message
    assert "Breastfeeding status, if relevant" in pregnancy.missing_information

    breastfeeding_patient = PatientInput.model_validate(
        {"breastfeeding_status": "breastfeeding"}
    )
    breastfeeding = next(
        item
        for item in assess_patient_context(breastfeeding_patient, [])
        if item.domain == "pregnancy_lactation"
    )
    assert breastfeeding.status == "review_needed"


def test_weight_must_be_positive_and_bounded():
    with pytest.raises(ValidationError):
        PatientInput.model_validate({"weight_kg": 0})


def test_current_dose_context_does_not_claim_to_validate_dose_ranges():
    patient = PatientInput.model_validate(
        {
            "age": 40,
            "weight_kg": 72,
            "pregnancy_status": "not_pregnant",
            "breastfeeding_status": "not_breastfeeding",
        }
    )
    result = next(
        item
        for item in assess_patient_context(
            patient,
            [
                current_medication(
                    "Medicine A",
                    ingredient="ingredient a",
                    dosage="100 mg",
                    frequency="twice daily",
                )
            ],
        )
        if item.domain == "dosage"
    )

    assert result.status == "provided_not_interpreted"
    assert "does not compare" in result.message
    assert "validate prescribing appropriateness" in result.message
