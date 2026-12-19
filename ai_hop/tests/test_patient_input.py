import pytest
from pydantic import ValidationError

from app import analyze_patient
from schemas.patient import PatientInput


def test_valid_patient_input_is_reported(monkeypatch):
    monkeypatch.setattr(
        "app.extract_with_llm",
        lambda text, model: (
            None,
            [
                "LLM extraction was not run because GOOGLE_API_KEY is not configured."
            ],
        ),
    )
    monkeypatch.setattr("app.normalize_medications", lambda medications: [])
    monkeypatch.setattr(
        "app.retrieve_evidence",
        lambda normalized: {
            "evidence": [],
            "sources_used": [],
            "source_status": {},
            "status": "not_requested",
            "interaction_check_status": "unavailable",
            "errors": [],
        },
    )

    result = analyze_patient(
        {
            "transcript": "  Fictional patient takes metformin twice daily.  ",
            "age": 68,
            "allergies": ["  penicillin  ", ""],
            "medications": [
                {
                    "name": "  metformin  ",
                    "dosage": "500 mg",
                    "status": "current",
                }
            ],
            "lab_results": {"  eGFR  ": " 45 mL/min "},
        }
    )

    assert result["status"] == "completed_with_limitations"
    assert result["requires_doctor_review"] is True
    assert result["medication_summary"] == []
    assert result["disclaimer"]
    assert result["clinical_validation_status"] == "incomplete"
    assert result["patient_context_assessments"]


def test_invalid_age_returns_structured_error():
    result = analyze_patient({"age": 121})

    assert result["status"] == "invalid_input"
    assert result["requires_doctor_review"] is True
    assert result["errors"]


def test_invalid_input_returns_backend_friendly_error():
    result = analyze_patient({"age": "not-an-age"})

    assert result["status"] == "invalid_input"
    assert result["requires_doctor_review"] is True
    assert result["errors"]


def test_unknown_top_level_field_is_rejected():
    with pytest.raises(ValidationError):
        PatientInput.model_validate({"unknown_field": "value"})


def test_empty_allergy_list_does_not_mean_no_known_allergies():
    patient = PatientInput.model_validate({"allergies": []})

    assert patient.allergies == []
    assert patient.allergy_history_status == "unknown"


def test_no_known_allergies_requires_explicit_status():
    patient = PatientInput.model_validate(
        {"allergies": [], "allergy_history_status": "none_known"}
    )

    assert patient.allergy_history_status == "none_known"


def test_text_only_input_is_valid(monkeypatch):
    monkeypatch.setattr(
        "app.extract_with_llm",
        lambda text, model: (
            None,
            [
                "LLM extraction was not run because GOOGLE_API_KEY is not configured."
            ],
        ),
    )
    monkeypatch.setattr("app.normalize_medications", lambda medications: [])
    monkeypatch.setattr(
        "app.retrieve_evidence",
        lambda normalized: {
            "evidence": [],
            "sources_used": [],
            "source_status": {},
            "status": "not_requested",
            "interaction_check_status": "unavailable",
            "errors": [],
        },
    )

    result = analyze_patient(
        {"transcript": "The fictional patient takes atenolol every morning."}
    )

    assert result["status"] == "completed_with_limitations"
    assert result["medication_summary"] == []
    assert result["extraction_status"] == "not_configured"
