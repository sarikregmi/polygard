from dataclasses import dataclass
from typing import Literal

from ai.ddinter_database import DDInterDatabase, normalize_ddinter_name
from ai.medication_normalizer import NormalizedMedication


MappingStatus = Literal["matched", "unmatched", "ambiguous"]
MappingMethod = Literal["exact_name", "curated_alias"]
CURATED_DDINTER_NAME_ALIASES = {
    "aspirin": ("acetylsalicylic acid",),
    "paracetamol": ("acetaminophen",),
}


@dataclass(frozen=True)
class MedicationMapping:
    medication: NormalizedMedication
    status: MappingStatus
    ddinter_id: str | None = None
    ddinter_name: str | None = None
    candidate_ids: tuple[str, ...] = ()
    reason: str | None = None
    match_method: MappingMethod | None = None


def map_medication(
    medication: NormalizedMedication,
    database: DDInterDatabase,
) -> MedicationMapping:
    """Match only the supplied active-ingredient name, never an RxCUI."""
    ingredient = medication.active_ingredient
    if not ingredient or not ingredient.strip():
        return MedicationMapping(
            medication=medication,
            status="unmatched",
            reason="active_ingredient_missing",
        )

    candidate_ids = tuple(sorted(database.find_drug_ids(ingredient)))
    match_method: MappingMethod = "exact_name"
    matched_name = ingredient
    if not candidate_ids:
        aliases = CURATED_DDINTER_NAME_ALIASES.get(
            normalize_ddinter_name(ingredient),
            (),
        )
        candidate_ids = tuple(
            sorted(
                {
                    ddinter_id
                    for alias in aliases
                    for ddinter_id in database.find_drug_ids(alias)
                }
            )
        )
        match_method = "curated_alias"
        if len(candidate_ids) == 1:
            matched_name = next(
                alias
                for alias in aliases
                if candidate_ids[0] in database.find_drug_ids(alias)
            )
    if not candidate_ids:
        return MedicationMapping(
            medication=medication,
            status="unmatched",
            reason="no_exact_ddinter_name",
        )
    if len(candidate_ids) > 1:
        return MedicationMapping(
            medication=medication,
            status="ambiguous",
            candidate_ids=candidate_ids,
            reason="name_maps_to_multiple_ddinter_ids",
        )

    ddinter_id = candidate_ids[0]
    return MedicationMapping(
        medication=medication,
        status="matched",
        ddinter_id=ddinter_id,
        ddinter_name=database.name_for(matched_name, ddinter_id),
        candidate_ids=candidate_ids,
        match_method=match_method,
    )
