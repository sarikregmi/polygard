from dataclasses import dataclass
from typing import Literal

from ai.ddinter_database import (
    DDInterDatabase,
    DDInterRecord,
    load_ddinter_database,
)
from ai.medication_mapper import MedicationMapping, map_medication
from ai.medication_normalizer import NormalizedMedication


InteractionCheckStatus = Literal[
    "not_requested",
    "completed",
    "incomplete",
]


@dataclass(frozen=True)
class InteractionFinding:
    medication_a: NormalizedMedication
    medication_b: NormalizedMedication
    ddinter_id_a: str
    ddinter_id_b: str
    records: tuple[DDInterRecord, ...]

    @property
    def levels(self) -> tuple[str, ...]:
        level_order = {"Minor": 0, "Moderate": 1, "Major": 2, "Unknown": 3}
        return tuple(sorted(
            {record.level for record in self.records},
            key=lambda level: (level_order.get(level, 4), level),
        ))

    @property
    def has_conflicting_levels(self) -> bool:
        return len(self.levels) > 1


@dataclass(frozen=True)
class DuplicateIngredientGroup:
    ddinter_id: str
    ddinter_name: str
    medications: tuple[NormalizedMedication, ...]


@dataclass(frozen=True)
class InteractionCheckResult:
    status: InteractionCheckStatus
    findings: tuple[InteractionFinding, ...]
    mappings: tuple[MedicationMapping, ...]
    duplicate_ingredients: tuple[DuplicateIngredientGroup, ...]
    checked_pair_count: int

    @property
    def unmapped_medications(self) -> tuple[MedicationMapping, ...]:
        return tuple(
            mapping for mapping in self.mappings if mapping.status != "matched"
        )


def check_interactions(
    medications: list[NormalizedMedication],
    database: DDInterDatabase | None = None,
) -> InteractionCheckResult:
    """Check all eligible current-medication pairs against local DDInter data."""
    current_medications = [
        medication
        for medication in medications
        if medication.status == "current"
    ]
    if not current_medications:
        return InteractionCheckResult(
            status="not_requested",
            findings=(),
            mappings=(),
            duplicate_ingredients=(),
            checked_pair_count=0,
        )

    database = database or load_ddinter_database()
    mappings = tuple(
        map_medication(medication, database)
        for medication in current_medications
    )
    groups_by_id: dict[str, list[NormalizedMedication]] = {}
    names_by_id: dict[str, str] = {}
    for mapping in mappings:
        if mapping.status == "matched" and mapping.ddinter_id and mapping.ddinter_name:
            groups_by_id.setdefault(mapping.ddinter_id, []).append(mapping.medication)
            names_by_id[mapping.ddinter_id] = mapping.ddinter_name

    duplicate_ingredients = tuple(
        DuplicateIngredientGroup(
            ddinter_id=ddinter_id,
            ddinter_name=names_by_id[ddinter_id],
            medications=tuple(group),
        )
        for ddinter_id, group in sorted(groups_by_id.items())
        if len(group) > 1
    )

    findings_by_pair: dict[
        tuple[str, str],
        InteractionFinding,
    ] = {}
    checked_pair_count = 0
    for index, mapping_a in enumerate(mappings):
        if mapping_a.status != "matched" or mapping_a.ddinter_id is None:
            continue
        for mapping_b in mappings[index + 1:]:
            if mapping_b.status != "matched" or mapping_b.ddinter_id is None:
                continue
            if mapping_a.ddinter_id == mapping_b.ddinter_id:
                continue
            checked_pair_count += 1
            records = database.find_interaction(
                mapping_a.ddinter_id,
                mapping_b.ddinter_id,
            )
            if not records:
                continue
            pair_key = tuple(sorted((mapping_a.ddinter_id, mapping_b.ddinter_id)))
            findings_by_pair.setdefault(
                pair_key,
                InteractionFinding(
                    medication_a=mapping_a.medication,
                    medication_b=mapping_b.medication,
                    ddinter_id_a=mapping_a.ddinter_id,
                    ddinter_id_b=mapping_b.ddinter_id,
                    records=records,
                ),
            )

    return InteractionCheckResult(
        status="incomplete" if any(
            mapping.status != "matched" for mapping in mappings
        ) else "completed",
        findings=tuple(findings_by_pair.values()),
        mappings=mappings,
        duplicate_ingredients=duplicate_ingredients,
        checked_pair_count=checked_pair_count,
    )
