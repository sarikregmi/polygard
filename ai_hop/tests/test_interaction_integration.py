import csv

import pytest

from ai.ddinter_database import (
    DDINTER_CATEGORIES,
    DDINTER_COLUMNS,
    DDInterDatabaseError,
    load_ddinter_database,
)
from ai.interaction_checker import check_interactions
from ai.medication_normalizer import NormalizedMedication
from app import analyze_patient, check_local_interactions


def create_database(tmp_path):
    row = {
        "DDInterID_A": "DDInter1",
        "Drug_A": "Ingredient A",
        "DDInterID_B": "DDInter2",
        "Drug_B": "Ingredient B",
        "Level": "Major",
    }
    for category in DDINTER_CATEGORIES:
        path = tmp_path / f"ddinter_downloads_code_{category}.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=DDINTER_COLUMNS)
            writer.writeheader()
            if category == "A":
                writer.writerow(row)
            elif category == "B":
                writer.writerow(
                    {
                        **row,
                        "DDInterID_A": row["DDInterID_B"],
                        "Drug_A": row["Drug_B"],
                        "DDInterID_B": row["DDInterID_A"],
                        "Drug_B": row["Drug_A"],
                        "Level": "Unknown",
                    }
                )


def normalized_medications(_medications):
    return [
        NormalizedMedication(
            original_name="Brand A",
            active_ingredient="Ingredient A",
            status="current",
            normalization_status="exact",
        ),
        NormalizedMedication(
            original_name="Brand B",
            active_ingredient="Ingredient B",
            status="current",
            normalization_status="exact",
        ),
    ]


def no_evidence(_medications):
    return {
        "evidence": [],
        "sources_used": [],
        "source_status": {},
        "status": "not_requested",
        "interaction_check_status": "unavailable",
        "errors": [],
    }


def test_app_reports_ddinter_pair_with_source_provenance(monkeypatch, tmp_path):
    create_database(tmp_path)
    monkeypatch.setattr("app.normalize_medications", normalized_medications)
    monkeypatch.setattr("app.retrieve_evidence", no_evidence)
    monkeypatch.setattr(
        "app.check_interactions",
        lambda medications: check_interactions(
            medications,
            load_ddinter_database(tmp_path),
        ),
    )

    result = analyze_patient({"medications": [{"name": "sample"}]})

    assert result["interaction_check_status"] == "completed"
    assert result["interaction_pair_count"] == 1
    assert result["interaction_findings_count"] == 1
    assert [
        mapping["ddinter_id"]
        for mapping in result["ddinter_medication_mappings"]
    ] == ["DDInter1", "DDInter2"]
    risk = next(
        risk
        for risk in result["potential_risks"]
        if risk["risk_type"] == "ddinter_listed_pair"
    )
    assert risk["severity"] == "unknown"
    assert risk["ddinter_levels"] == ["Major", "Unknown"]
    assert risk["ddinter_level_conflict"] is True
    assert risk["ddinter_records"][0]["source"] == "DDInter 2.0"
    assert risk["ddinter_records"][0]["source_file"] == (
        "ddinter_downloads_code_A.csv"
    )
    assert risk["ddinter_records"][0]["source_row"] == 2
    assert risk["ddinter_records"][1]["source_file"] == (
        "ddinter_downloads_code_B.csv"
    )
    assert risk["ddinter_records"][1]["source_row"] == 2
    assert any("unlisted pair" in warning for warning in result["processing_warnings"])


def test_local_interaction_check_does_not_use_remote_normalization(
    monkeypatch,
    tmp_path,
):
    create_database(tmp_path)
    database = load_ddinter_database(tmp_path)
    monkeypatch.setattr(
        "app.check_interactions",
        lambda medications: check_interactions(medications, database),
    )
    monkeypatch.setattr(
        "app.normalize_medications",
        lambda _medications: pytest.fail("Local checks must not call RxNorm"),
    )
    monkeypatch.setattr(
        "app.retrieve_evidence",
        lambda _medications: pytest.fail("Local checks must not call label APIs"),
    )

    report = check_local_interactions([
        {"name": "Ingredient A", "dosage": "5 mg"},
        {"name": "Ingredient B", "dosage": "10 mg"},
    ])

    assert report["interaction_check_status"] == "completed"
    assert report["interaction_pair_count"] == 1
    assert report["interaction_findings_count"] == 1
    assert any(
        risk["risk_type"] == "ddinter_listed_pair"
        and risk["ddinter_levels"] == ["Major", "Unknown"]
        for risk in report["potential_risks"]
    )


def test_missing_dataset_is_reported_as_unavailable(monkeypatch):
    monkeypatch.setattr("app.normalize_medications", normalized_medications)
    monkeypatch.setattr("app.retrieve_evidence", no_evidence)

    def failed_check(_medications):
        raise DDInterDatabaseError("Missing or empty DDInter file")

    monkeypatch.setattr("app.check_interactions", failed_check)
    result = analyze_patient({"medications": [{"name": "sample"}]})

    assert result["interaction_check_status"] == "unavailable"
    assert any(
        "DDInter interaction check unavailable" in warning
        for warning in result["processing_warnings"]
    )


def test_app_handles_unavailable_label_apis_and_unmatched_current_medicine(
    monkeypatch,
    tmp_path,
):
    create_database(tmp_path)
    monkeypatch.setattr(
        "app.normalize_medications",
        lambda _medications: [
            NormalizedMedication(
                original_name="Brand A",
                active_ingredient="Ingredient A",
                status="current",
                normalization_status="exact",
            ),
            NormalizedMedication(
                original_name="Brand B",
                active_ingredient="Ingredient B",
                status="current",
                normalization_status="exact",
            ),
            NormalizedMedication(
                original_name="Unidentified local medicine",
                status="current",
                normalization_status="unmatched",
            ),
        ],
    )
    monkeypatch.setattr(
        "app.retrieve_evidence",
        lambda _medications: {
            "evidence": [],
            "sources_used": [],
            "source_status": {
                "DailyMed": "unavailable",
                "openFDA": "unavailable",
                "DrugCentral": "not_integrated",
            },
            "status": "unavailable",
            "interaction_check_status": "unavailable",
            "errors": ["Label APIs are unavailable."],
        },
    )
    monkeypatch.setattr(
        "app.check_interactions",
        lambda medications: check_interactions(
            medications,
            load_ddinter_database(tmp_path),
        ),
    )

    result = analyze_patient(
        {
            "medications": [
                {"name": "Brand A", "active_ingredient": "Ingredient A"},
                {"name": "Brand B", "active_ingredient": "Ingredient B"},
                {"name": "Unidentified local medicine"},
            ]
        }
    )

    assert result["evidence_retrieval_status"] == "unavailable"
    assert result["interaction_check_status"] == "incomplete"
    assert result["interaction_findings_count"] == 1
    assert result["evidence_sources_used"] == []
    assert result["ddinter_medication_mappings"][-1]["status"] == "unmatched"
    assert any("Label APIs are unavailable" in warning for warning in result["processing_warnings"])


def test_app_reports_duplicate_ingredients_found_by_curated_alias(
    monkeypatch,
    tmp_path,
):
    row = {
        "DDInterID_A": "DDInter14",
        "Drug_A": "Acetaminophen",
        "DDInterID_B": "DDInter2",
        "Drug_B": "Ingredient B",
        "Level": "Moderate",
    }
    for category in DDINTER_CATEGORIES:
        path = tmp_path / f"ddinter_downloads_code_{category}.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=DDINTER_COLUMNS)
            writer.writeheader()
            if category == "A":
                writer.writerow(row)

    monkeypatch.setattr(
        "app.normalize_medications",
        lambda _medications: [
            NormalizedMedication(
                original_name="Paracetamol",
                active_ingredient="paracetamol",
                status="current",
                normalization_status="exact",
            ),
            NormalizedMedication(
                original_name="Acetaminophen",
                active_ingredient="acetaminophen",
                status="current",
                normalization_status="exact",
            ),
        ],
    )
    monkeypatch.setattr("app.retrieve_evidence", no_evidence)
    monkeypatch.setattr(
        "app.check_interactions",
        lambda medications: check_interactions(
            medications,
            load_ddinter_database(tmp_path),
        ),
    )

    result = analyze_patient({"medications": [{"name": "sample"}]})

    duplicates = [
        risk
        for risk in result["potential_risks"]
        if risk["risk_type"] == "duplicate_active_ingredient"
    ]
    assert len(duplicates) == 1
    assert duplicates[0]["ddinter_ingredient_id"] == "DDInter14"
    assert [
        mapping["match_method"]
        for mapping in result["ddinter_medication_mappings"]
    ] == ["curated_alias", "exact_name"]
