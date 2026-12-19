import argparse
import itertools
import json
import re
from pathlib import Path
from typing import Any


CLINICIAN_ROLES = {"pharmacist", "physician"}


def score_clinician_reviews(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Score only fully adjudicated cases; never treat pending labels as negatives."""
    seen_case_ids = set()
    reviewed = []
    pending_count = 0

    for case in cases:
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError("Every clinical validation case needs a case_id")
        if case_id in seen_case_ids:
            raise ValueError(f"Duplicate clinical validation case_id: {case_id}")
        seen_case_ids.add(case_id)

        review_status = case.get("review_status")
        if review_status not in {"pending", "reviewed"}:
            raise ValueError(
                f"Case {case_id} review_status must be pending or reviewed"
            )
        if review_status == "pending":
            pending_count += 1
            continue
        reviewer = case.get("expert_review")
        if not isinstance(reviewer, dict):
            raise ValueError(f"Reviewed case {case_id} needs expert_review metadata")
        if reviewer.get("role") not in CLINICIAN_ROLES:
            raise ValueError(
                f"Reviewed case {case_id} must be reviewed by a pharmacist or physician"
            )
        if not isinstance(reviewer.get("reviewer_code"), str) or not (
            reviewer["reviewer_code"].strip()
        ):
            raise ValueError(
                f"Reviewed case {case_id} needs a non-identifying reviewer_code"
            )
        if not isinstance(reviewer.get("reviewed_at"), str) or not (
            reviewer["reviewed_at"].strip()
        ):
            raise ValueError(f"Reviewed case {case_id} needs a reviewed_at date")

        current_ingredients = case.get("current_ingredients")
        expected_pairs = case.get("expert_expected_interaction_pairs")
        predicted_pairs = case.get("system_reported_interaction_pairs")
        if not isinstance(current_ingredients, list) or not all(
            isinstance(value, str) and value.strip()
            for value in current_ingredients
        ):
            raise ValueError(
                f"Reviewed case {case_id} needs current_ingredients"
            )
        if not isinstance(expected_pairs, list):
            raise ValueError(
                f"Reviewed case {case_id} needs expert_expected_interaction_pairs"
            )
        if not isinstance(predicted_pairs, list):
            raise ValueError(
                f"Reviewed case {case_id} needs system_reported_interaction_pairs"
            )

        possible_pairs = {
            pair_key(*pair)
            for pair in itertools.combinations(
                sorted(
                    {
                        normalize_ingredient(name)
                        for name in current_ingredients
                        if normalize_ingredient(name)
                    }
                ),
                2,
            )
        }
        expected = parse_pairs(expected_pairs, case_id, "expert_expected")
        predicted = parse_pairs(predicted_pairs, case_id, "system_reported")
        invalid_expected = expected - possible_pairs
        if invalid_expected:
            raise ValueError(
                f"Expert labels in {case_id} include pairs not in the "
                "current ingredient list"
            )
        reviewed.append((case_id, possible_pairs, expected, predicted))

    if not reviewed:
        return {
            "status": "incomplete",
            "reviewed_case_count": 0,
            "pending_case_count": pending_count,
            "metrics": None,
            "message": "No pharmacist- or physician-reviewed cases are available.",
        }

    true_positive = false_positive = false_negative = true_negative = 0
    out_of_scope_predictions = 0
    for _, possible_pairs, expected, predicted in reviewed:
        true_positive += len(expected & predicted)
        false_negative += len(expected - predicted)
        false_positive += len(predicted - expected)
        true_negative += len(possible_pairs - (expected | predicted))
        out_of_scope_predictions += len(predicted - possible_pairs)

    precision = ratio(true_positive, true_positive + false_positive)
    recall = ratio(true_positive, true_positive + false_negative)
    false_negative_rate = ratio(
        false_negative,
        true_positive + false_negative,
    )
    return {
        "status": "incomplete" if pending_count else "scored_not_clinically_certified",
        "reviewed_case_count": len(reviewed),
        "pending_case_count": pending_count,
        "out_of_scope_predictions": out_of_scope_predictions,
        "metrics": {
            "true_positive": true_positive,
            "false_positive": false_positive,
            "false_negative": false_negative,
            "true_negative": true_negative,
            "precision": precision,
            "recall": recall,
            "false_negative_rate": false_negative_rate,
        },
        "message": (
            "Metrics summarize this reviewed test set only; they do not establish "
            "clinical safety, generalizability, or readiness for patient care."
        ),
    }


def parse_pairs(
    pairs: list[Any],
    case_id: str,
    field_name: str,
) -> set[tuple[str, str]]:
    parsed = set()
    for pair in pairs:
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or not all(isinstance(value, str) and value.strip() for value in pair)
        ):
            raise ValueError(
                f"{field_name} pairs in {case_id} must be two ingredient names"
            )
        first, second = pair_key(pair[0], pair[1])
        if not first or not second or first == second:
            raise ValueError(f"Invalid {field_name} pair in {case_id}")
        parsed.add((first, second))
    return parsed


def pair_key(first: str, second: str) -> tuple[str, str]:
    return tuple(sorted((normalize_ingredient(first), normalize_ingredient(second))))


def normalize_ingredient(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def ratio(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Score PolyGard pair findings against clinician-reviewed cases."
    )
    parser.add_argument(
        "dataset",
        nargs="?",
        default=str(Path(__file__).with_name("clinical_validation_cases.json")),
    )
    args = parser.parse_args()
    dataset_path = Path(args.dataset)
    with dataset_path.open(encoding="utf-8") as source:
        dataset = json.load(source)
    result = score_clinician_reviews(dataset["cases"])
    result["dataset_version"] = dataset.get("dataset_version")
    result["clinical_validation_status"] = "incomplete"
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
