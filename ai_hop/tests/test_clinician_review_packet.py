import csv

from ai.ddinter_database import DDINTER_CATEGORIES, DDINTER_COLUMNS, load_ddinter_database
from evaluation.prepare_clinician_review import build_clinician_review_packet


def test_offline_review_packet_includes_ddinter_findings_and_blank_expert_fields(
    tmp_path,
):
    row = {
        "DDInterID_A": "DDInter1951",
        "Drug_A": "Warfarin",
        "DDInterID_B": "DDInter20",
        "Drug_B": "Acetylsalicylic acid",
        "Level": "Major",
    }
    for category in DDINTER_CATEGORIES:
        path = tmp_path / f"ddinter_downloads_code_{category}.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=DDINTER_COLUMNS)
            writer.writeheader()
            if category == "A":
                writer.writerow(row)
    database = load_ddinter_database(tmp_path)
    dataset = {
        "dataset_version": "test-version",
        "sources": {},
        "cases": [
            {
                "case_id": "fictional-pair",
                "description": "Fictional test only.",
                "patient_data": {
                    "medications": [
                        {
                            "name": "warfarin",
                            "active_ingredient": "warfarin",
                            "status": "current",
                        },
                        {
                            "name": "aspirin",
                            "active_ingredient": "aspirin",
                            "status": "current",
                        },
                    ]
                },
                "review_status": "pending",
                "expert_review": None,
                "expert_expected_interaction_pairs": None,
                "system_reported_interaction_pairs": None,
            }
        ],
    }

    packet = build_clinician_review_packet(dataset, database=database)
    case = packet["cases"][0]
    risks = case["polyGard_report"]["potential_risks"]
    finding = next(risk for risk in risks if risk["risk_type"] == "ddinter_listed_pair")

    assert packet["clinical_validation_status"] == "incomplete"
    assert packet["analysis_mode"]["drug_labels"].startswith(
        "DailyMed and openFDA were not queried"
    )
    assert case["system_reported_interaction_pairs"] == [
        ["aspirin", "warfarin"]
    ]
    assert finding["ddinter_records"][0]["level"] == "Major"
    assert case["expert_review"]["role"] is None
    assert case["expert_expected_interaction_pairs"] is None
    assert case["expert_review"]["disagreement_notes"] == []


def test_packet_preserves_unmatched_medicine_and_does_not_infer_interaction(
    tmp_path,
):
    for category in DDINTER_CATEGORIES:
        path = tmp_path / f"ddinter_downloads_code_{category}.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=DDINTER_COLUMNS)
            writer.writeheader()
            if category == "A":
                writer.writerow(
                    {
                        "DDInterID_A": "DDInter1",
                        "Drug_A": "Metformin",
                        "DDInterID_B": "DDInter2",
                        "Drug_B": "Ingredient B",
                        "Level": "Major",
                    }
                )
    database = load_ddinter_database(tmp_path)
    packet = build_clinician_review_packet(
        {
            "cases": [
                {
                    "case_id": "fictional-unknown",
                    "patient_data": {
                        "medications": [
                            {
                                "name": "metformin",
                                "active_ingredient": "metformin",
                                "status": "current",
                            },
                            {
                                "name": "unidentified product",
                                "status": "current",
                            },
                        ]
                    },
                    "review_status": "pending",
                    "expert_review": None,
                    "expert_expected_interaction_pairs": None,
                    "system_reported_interaction_pairs": None,
                }
            ]
        },
        database=database,
    )

    report = packet["cases"][0]["polyGard_report"]
    assert report["interaction_check_status"] == "incomplete"
    assert report["ddinter_medication_mappings"][1]["status"] == "unmatched"
    assert report["interaction_findings_count"] == 0
    assert packet["cases"][0]["system_reported_interaction_pairs"] == []
