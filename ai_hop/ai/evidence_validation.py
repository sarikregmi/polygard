from pydantic import ValidationError

from schemas.evidence import EvidenceItem


def validate_evidence(
    evidence_items: list[dict],
) -> tuple[list[EvidenceItem], list[str]]:
    validated = []
    errors = []

    for index, item in enumerate(evidence_items):
        if not isinstance(item, dict):
            errors.append(f"Evidence item {index + 1} failed schema validation.")
            continue
        try:
            validated.append(EvidenceItem.model_validate(item))
        except ValidationError:
            errors.append(f"Evidence item {index + 1} failed schema validation.")

    return validated, errors
