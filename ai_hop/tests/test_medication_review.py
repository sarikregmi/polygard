import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from ai.medication_review import (
    GeminiMedicationReview,
    MedicationReviewContext,
    MedicationReviewNotConfigured,
    review_medications,
)


def test_gemini_review_uses_model_and_validates_structured_output(
    monkeypatch,
):
    captured = {}

    class FakeModels:
        def generate_content(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                text=json.dumps({
                    "general_risks": {
                        "assessment": "A general concern needs review.",
                        "concerns": [
                            {
                                "medications": ["Medicine A"],
                                "compounds": ["Unverified compound"],
                                "concern": "Check this potential risk.",
                                "clinician_check": "Verify the current prescription.",
                            }
                        ],
                    },
                    "condition_specific_risks": {
                        "assessment": "No specific concern identified.",
                        "concerns": [],
                    },
                    "polypharmacy_assessment": {
                        "status": "potential_concern",
                        "assessment": "Review for inappropriate duplication.",
                        "clinician_check": "Reconcile the medication list.",
                    },
                })
            )

    class FakeClient:
        models = FakeModels()

    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    monkeypatch.setenv("GOOGLE_MODEL", "gemini-3.5-flash")
    monkeypatch.setattr(
        "ai.medication_review.create_gemini_client",
        lambda api_key: FakeClient(),
    )

    review = review_medications({
        "age": 30,
        "sex": "female",
        "weight_kg": 62.5,
        "conditions": ["Hypertension"],
        "gastrointestinal_bleeding_or_ulcer_status": "unknown",
        "ingredient_mappings": [
            {
                "medication": "Medicine A",
                "compound": "Ingredient A",
                "status": "matched",
            },
            {
                "medication": "Medicine B",
                "compound": None,
                "status": "unmatched",
            }
        ],
        "ddinter_check_status": "completed",
        "ddinter_pair_count": 1,
        "ddinter_findings": [
            {
                "medications": ["Medicine A", "Medicine B"],
                "levels": ["Major"],
            }
        ],
        "medications": [
            {
                "name": "Medicine A",
                "dosage": "10 mg",
                "frequency": "once daily",
            }
        ],
    })

    assert isinstance(review, GeminiMedicationReview)
    assert set(review.model_dump()) == {
        "general_risks",
        "condition_specific_risks",
        "polypharmacy_assessment",
    }
    assert review.general_risks.concerns[0].medications == ["Medicine A"]
    assert review.general_risks.concerns[0].compounds == ["Ingredient A"]
    assert review.polypharmacy_assessment.status == "potential_concern"
    assert captured["model"] == "gemini-3.5-flash"
    assert captured["config"]["response_schema"] is GeminiMedicationReview
    assert "Medicine A" in captured["contents"]
    assert "patient_name" not in captured["contents"]
    assert "medical_id" not in captured["contents"]
    assert "phone" not in captured["contents"]
    assert "email" not in captured["contents"]
    assert "DDInter" in captured["contents"]
    assert "Major" in captured["contents"]
    assert "possible inappropriate duplication" in captured["contents"]
    assert "general_risks" in captured["contents"]
    assert "condition_specific_risks" in captured["contents"]
    assert "polypharmacy_assessment" in captured["contents"]
    assert "no condition-specific conclusion can be made" in captured["contents"]
    assert "There is no universal medication-count rule" in captured["contents"]
    assert "Do not include missing-information lists" in captured["contents"]
    assert "gastrointestinal_bleeding_or_ulcer_status" in captured["contents"]
    assert "Ingredient A" in captured["contents"]


def test_review_context_rejects_patient_identifiers():
    with pytest.raises(ValidationError):
        MedicationReviewContext.model_validate({
            "age": 30,
            "medications": [{"name": "Medicine A"}],
            "patient_name": "Test Patient",
            "medical_id": "NP-0000-0000-0",
        })


def test_gemini_output_schema_omits_unsupported_extra_property_rules():
    schema = GeminiMedicationReview.model_json_schema()
    nodes = [schema]
    while nodes:
        node = nodes.pop()
        if isinstance(node, dict):
            assert "additionalProperties" not in node
            nodes.extend(node.values())
        elif isinstance(node, list):
            nodes.extend(node)


def test_review_requires_gemini_api_key(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(MedicationReviewNotConfigured):
        review_medications({
            "medications": [{"name": "Medicine A"}],
        })
