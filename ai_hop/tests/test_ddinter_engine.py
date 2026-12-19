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


def write_database(tmp_path, category_rows):
    for category in DDINTER_CATEGORIES:
        path = tmp_path / f"ddinter_downloads_code_{category}.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=DDINTER_COLUMNS)
            writer.writeheader()
            writer.writerows(category_rows.get(category, []))
    return load_ddinter_database(tmp_path)


def record(id_a, drug_a, id_b, drug_b, level="Moderate"):
    return {
        "DDInterID_A": id_a,
        "Drug_A": drug_a,
        "DDInterID_B": id_b,
        "Drug_B": drug_b,
        "Level": level,
    }


def medication(
    name,
    ingredient=None,
    status="current",
    rx_cui=None,
    normalized_name=None,
):
    return NormalizedMedication(
        original_name=name,
        normalized_name=normalized_name,
        rx_cui=rx_cui,
        active_ingredient=ingredient,
        status=status,
        normalization_status="exact",
    )


def test_reversed_pairs_are_found_and_duplicate_rows_keep_provenance(tmp_path):
    database = write_database(
        tmp_path,
        {
            "A": [record("DDInter1", "Ingredient A", "DDInter2", "Ingredient B")],
            "B": [
                record(
                    "DDInter2",
                    "Ingredient B",
                    "DDInter1",
                    "Ingredient A",
                    level="Unknown",
                )
            ],
        },
    )

    result = check_interactions(
        [
            medication("Brand A", ingredient="ingredient a"),
            medication("Brand B", ingredient="INGREDIENT B"),
        ],
        database,
    )

    assert result.status == "completed"
    assert result.checked_pair_count == 1
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.levels == ("Moderate", "Unknown")
    assert finding.has_conflicting_levels is True
    assert [
        (item.source_file, item.source_row)
        for item in finding.records
    ] == [
        ("ddinter_downloads_code_A.csv", 2),
        ("ddinter_downloads_code_B.csv", 2),
    ]


def test_missing_pair_for_mapped_medicines_has_no_finding(tmp_path):
    database = write_database(
        tmp_path,
        {
            "A": [
                record("DDInter1", "Ingredient A", "DDInter2", "Ingredient B"),
                record("DDInter3", "Ingredient C", "DDInter4", "Ingredient D"),
            ]
        },
    )

    result = check_interactions(
        [
            medication("Brand A", ingredient="Ingredient A"),
            medication("Brand C", ingredient="Ingredient C"),
        ],
        database,
    )

    assert result.status == "completed"
    assert result.checked_pair_count == 1
    assert result.findings == ()


def test_unmatched_medicine_makes_check_incomplete(tmp_path):
    database = write_database(
        tmp_path,
        {"A": [record("DDInter1", "Ingredient A", "DDInter2", "Ingredient B")]},
    )

    result = check_interactions(
        [
            medication("Brand A", ingredient="Ingredient A"),
            medication("Unknown brand", ingredient="Unknown ingredient"),
        ],
        database,
    )

    assert result.status == "incomplete"
    assert result.findings == ()
    assert result.unmapped_medications[0].reason == "no_exact_ddinter_name"


def test_rxnorm_id_and_normalized_product_name_are_never_used_for_mapping(tmp_path):
    database = write_database(
        tmp_path,
        {"A": [record("DDInter1", "Ingredient A", "DDInter2", "Ingredient B")]},
    )

    result = check_interactions(
        [
            medication(
                "Ingredient A",
                ingredient=None,
                rx_cui="DDInter1",
                normalized_name="Ingredient A",
            )
        ],
        database,
    )

    assert result.status == "incomplete"
    assert result.mappings[0].reason == "active_ingredient_missing"


def test_ambiguous_ddinter_name_does_not_select_an_id(tmp_path):
    database = write_database(
        tmp_path,
        {
            "A": [
                record("DDInter1", "Ingredient A", "DDInter2", "Ingredient B"),
                record("DDInter3", "Ingredient A", "DDInter4", "Ingredient D"),
            ]
        },
    )

    result = check_interactions(
        [medication("Brand A", ingredient="Ingredient A")],
        database,
    )

    assert result.mappings[0].status == "ambiguous"
    assert result.mappings[0].candidate_ids == ("DDInter1", "DDInter3")
    assert result.findings == ()


def test_curated_ingredient_alias_maps_to_dataset_name(tmp_path):
    database = write_database(
        tmp_path,
        {
            "A": [
                record(
                    "DDInter20",
                    "Acetylsalicylic acid",
                    "DDInter2",
                    "Ingredient B",
                )
            ]
        },
    )

    result = check_interactions(
        [medication("Aspirin", ingredient="aspirin")],
        database,
    )

    assert result.mappings[0].status == "matched"
    assert result.mappings[0].ddinter_id == "DDInter20"
    assert result.mappings[0].ddinter_name == "Acetylsalicylic acid"
    assert result.mappings[0].match_method == "curated_alias"


def test_previous_medicines_are_not_checked(tmp_path):
    database = write_database(
        tmp_path,
        {"A": [record("DDInter1", "Ingredient A", "DDInter2", "Ingredient B")]},
    )

    result = check_interactions(
        [
            medication("Old A", ingredient="Ingredient A", status="previous"),
            medication("Current B", ingredient="Ingredient B"),
        ],
        database,
    )

    assert result.status == "completed"
    assert result.mappings[0].medication.original_name == "Current B"
    assert result.checked_pair_count == 0
    assert result.findings == ()


def test_duplicate_ingredients_are_separate_from_pairwise_interactions(tmp_path):
    database = write_database(
        tmp_path,
        {"A": [record("DDInter1", "Ingredient A", "DDInter2", "Ingredient B")]},
    )

    result = check_interactions(
        [
            medication("Brand A", ingredient="Ingredient A"),
            medication("Generic A", ingredient="Ingredient A"),
            medication("Brand B", ingredient="Ingredient B"),
        ],
        database,
    )

    assert len(result.duplicate_ingredients) == 1
    assert result.duplicate_ingredients[0].ddinter_id == "DDInter1"
    assert len(result.duplicate_ingredients[0].medications) == 2
    assert len(result.findings) == 1
    assert result.checked_pair_count == 2


def test_missing_dataset_file_fails_with_specific_error(tmp_path):
    for category in DDINTER_CATEGORIES[:-1]:
        with (tmp_path / f"ddinter_downloads_code_{category}.csv").open(
            "w",
            encoding="utf-8",
            newline="",
        ) as stream:
            writer = csv.DictWriter(stream, fieldnames=DDINTER_COLUMNS)
            writer.writeheader()

    with pytest.raises(DDInterDatabaseError, match="Missing or empty DDInter file"):
        load_ddinter_database(tmp_path)


def test_no_current_medications_does_not_load_dataset():
    result = check_interactions(
        [medication("Old medicine", ingredient="Ingredient A", status="previous")]
    )

    assert result.status == "not_requested"
    assert result.mappings == ()
