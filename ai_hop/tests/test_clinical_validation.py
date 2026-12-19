import json
from pathlib import Path

import pytest

from evaluation.clinical_validation import score_clinician_reviews


def test_pending_clinician_cases_are_never_counted_as_negative():
    dataset_path = (
        Path(__file__).resolve().parents[1]
        / "evaluation"
        / "clinical_validation_cases.json"
    )
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))

    result = score_clinician_reviews(dataset["cases"])

    assert result["status"] == "incomplete"
    assert result["reviewed_case_count"] == 0
    assert result["pending_case_count"] == len(dataset["cases"])
    assert result["metrics"] is None


def test_reviewed_case_reports_pair_level_precision_recall_and_false_negative_rate():
    cases = [
        {
            "case_id": "fictional-reviewed-case",
            "review_status": "reviewed",
            "expert_review": {
                "role": "pharmacist",
                "reviewer_code": "reviewer-01",
                "reviewed_at": "2026-12-19",
            },
            "current_ingredients": ["Ingredient A", "Ingredient B", "Ingredient C"],
            "expert_expected_interaction_pairs": [
                ["ingredient a", "INGREDIENT B"],
                ["Ingredient B", "Ingredient C"],
            ],
            "system_reported_interaction_pairs": [
                ["Ingredient B", "Ingredient A"],
                ["Ingredient A", "Ingredient C"],
            ],
        }
    ]

    result = score_clinician_reviews(cases)

    assert result["status"] == "scored_not_clinically_certified"
    assert result["metrics"] == {
        "true_positive": 1,
        "false_positive": 1,
        "false_negative": 1,
        "true_negative": 0,
        "precision": 0.5,
        "recall": 0.5,
        "false_negative_rate": 0.5,
    }


def test_pending_case_keeps_partial_metrics_incomplete():
    reviewed_case = {
        "case_id": "reviewed",
        "review_status": "reviewed",
        "expert_review": {
            "role": "physician",
            "reviewer_code": "reviewer-02",
            "reviewed_at": "2026-12-19",
        },
        "current_ingredients": ["A", "B"],
        "expert_expected_interaction_pairs": [["A", "B"]],
        "system_reported_interaction_pairs": [["A", "B"]],
    }
    pending_case = {"case_id": "pending", "review_status": "pending"}

    result = score_clinician_reviews([reviewed_case, pending_case])

    assert result["status"] == "incomplete"
    assert result["reviewed_case_count"] == 1
    assert result["pending_case_count"] == 1
    assert result["metrics"]["true_positive"] == 1


def test_review_requires_pharmacist_or_physician_role():
    case = {
        "case_id": "reviewed",
        "review_status": "reviewed",
        "expert_review": {
            "role": "student",
            "reviewer_code": "reviewer-03",
            "reviewed_at": "2026-12-19",
        },
        "current_ingredients": ["A", "B"],
        "expert_expected_interaction_pairs": [],
        "system_reported_interaction_pairs": [],
    }

    with pytest.raises(ValueError, match="pharmacist or physician"):
        score_clinician_reviews([case])


def test_clinician_label_must_be_within_current_medication_pairs():
    case = {
        "case_id": "reviewed",
        "review_status": "reviewed",
        "expert_review": {
            "role": "pharmacist",
            "reviewer_code": "reviewer-04",
            "reviewed_at": "2026-12-19",
        },
        "current_ingredients": ["A", "B"],
        "expert_expected_interaction_pairs": [["A", "C"]],
        "system_reported_interaction_pairs": [],
    }

    with pytest.raises(ValueError, match="not in the current ingredient list"):
        score_clinician_reviews([case])


def test_unrecognized_review_status_is_not_silently_counted_as_pending():
    with pytest.raises(ValueError, match="review_status must be pending or reviewed"):
        score_clinician_reviews(
            [{"case_id": "invalid-status", "review_status": "approved"}]
        )
