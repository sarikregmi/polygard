import argparse
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import app as polygard_app  # noqa: E402
from ai.interaction_checker import check_interactions  # noqa: E402
from ai.medication_normalizer import NormalizedMedication  # noqa: E402


def build_clinician_review_packet(
    dataset: dict[str, Any],
    database=None,
) -> dict[str, Any]:
    """Run fictional cases offline and leave all expert labels blank."""
    original_normalizer = polygard_app.normalize_medications
    original_retrieval = polygard_app.retrieve_evidence
    original_checker = polygard_app.check_interactions

    polygard_app.normalize_medications = normalize_supplied_test_ingredients
    polygard_app.retrieve_evidence = label_retrieval_not_requested
    polygard_app.check_interactions = lambda medications: check_interactions(
        medications,
        database=database,
    )
    try:
        cases = copy.deepcopy(dataset["cases"])
        for case in cases:
            report = polygard_app.analyze_patient(case["patient_data"])
            case["polyGard_report"] = report
            case["system_reported_interaction_pairs"] = get_reported_pairs(report)
            case["expert_review"] = {
                "role": None,
                "reviewer_code": None,
                "reviewed_at": None,
                "overall_assessment": None,
                "disagreement_notes": [],
                "correction_notes": [],
            }
    finally:
        polygard_app.normalize_medications = original_normalizer
        polygard_app.retrieve_evidence = original_retrieval
        polygard_app.check_interactions = original_checker

    return {
        "packet_version": "0.1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "clinical_validation_status": "incomplete",
        "warning": (
            "Fictional scenarios only. System output is not expert assessment "
            "or a clinical recommendation."
        ),
        "analysis_mode": {
            "normalization": (
                "Offline test harness uses each case's explicit active_ingredient "
                "as supplied; it does not call RxNorm or verify ingredient identity."
            ),
            "drug_labels": (
                "DailyMed and openFDA were not queried. Label findings are absent, "
                "not negative."
            ),
            "interactions": (
                "Local DDInter data only. Unlisted pairs do not indicate absence "
                "of an interaction."
            ),
        },
        "sources": dataset.get("sources", {}),
        "dataset_version": dataset.get("dataset_version"),
        "cases": cases,
    }


def normalize_supplied_test_ingredients(
    medications: list[dict],
) -> list[NormalizedMedication]:
    normalized = []
    for medication in medications:
        ingredient = medication.get("active_ingredient")
        normalized.append(
            NormalizedMedication(
                original_name=medication["name"].strip(),
                active_ingredient=ingredient,
                dosage=medication.get("dosage"),
                frequency=medication.get("frequency"),
                route=medication.get("route"),
                status=medication.get("status", "uncertain"),
                start_date=medication.get("start_date"),
                stop_date=medication.get("stop_date"),
                normalization_status="unmatched",
            )
        )
    return normalized


def label_retrieval_not_requested(_medications: list) -> dict[str, Any]:
    return {
        "evidence": [],
        "sources_used": [],
        "source_status": {
            "DailyMed": "not_requested",
            "openFDA": "not_requested",
            "DrugCentral": "not_integrated",
        },
        "status": "not_requested",
        "interaction_check_status": "unavailable",
        "errors": [
            "Offline clinician-review packet generation did not query drug-label APIs."
        ],
    }


def get_reported_pairs(report: dict[str, Any]) -> list[list[str]]:
    ingredients_by_name = {
        medication["original_name"].casefold(): medication["active_ingredient"]
        for medication in report.get("medication_summary", [])
        if medication.get("active_ingredient")
    }
    pairs = set()
    for risk in report.get("potential_risks", []):
        if risk.get("risk_type") != "ddinter_listed_pair":
            continue
        medications = risk.get("medications", [])
        if len(medications) != 2:
            continue
        first, second = medications
        pair = tuple(
            sorted(
                (
                    ingredients_by_name.get(first.casefold(), first),
                    ingredients_by_name.get(second.casefold(), second),
                ),
                key=str.casefold,
            )
        )
        pairs.add(pair)
    return [
        list(pair)
        for pair in sorted(pairs, key=lambda pair: tuple(map(str.casefold, pair)))
    ]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate an offline, fictional clinician-review packet."
    )
    parser.add_argument(
        "--dataset",
        default=str(Path(__file__).with_name("clinical_validation_cases.json")),
    )
    parser.add_argument(
        "--output",
        default=str(Path(__file__).with_name("clinician_review_packet.json")),
    )
    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    output_path = Path(args.output)
    with dataset_path.open(encoding="utf-8") as source:
        dataset = json.load(source)
    packet = build_clinician_review_packet(dataset)
    output_path.write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(packet['cases'])} cases to {output_path}")
    print("Clinical validation status remains incomplete; expert fields are blank.")


if __name__ == "__main__":
    main()
