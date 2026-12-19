import re

from schemas.evidence import EvidenceItem
from schemas.report import PotentialRisk


STATUS_REVIEW = {
    "prescribed": (
        "This medicine is reported as prescribed, but use as a current medicine "
        "has not been confirmed."
    ),
    "recommended_change": (
        "A medication change was recommended; the patient's current use and "
        "whether the change occurred are not confirmed."
    ),
    "uncertain": (
        "The medication status is uncertain and should not be treated as a "
        "confirmed current medicine."
    ),
}


def analyze_risks(
    normalized_medications: list,
    patient_data: dict,
    evidence_items: list[dict],
) -> list[PotentialRisk]:
    risks = []
    current_medications = [
        medication
        for medication in normalized_medications
        if medication.status == "current"
    ]

    active_ingredients: dict[str, list] = {}
    for medication in current_medications:
        ingredient = medication.active_ingredient
        if ingredient:
            key = normalize_term(ingredient)
            active_ingredients.setdefault(key, []).append(medication)

    for ingredient, medicines in active_ingredients.items():
        if len(medicines) < 2:
            continue
        names = sorted(
            {medication.original_name for medication in medicines}
        )
        risks.append(
            PotentialRisk(
                risk_type="duplicate_active_ingredient",
                medications=names,
                possible_effect=(
                    "Two current medication entries have the same reported or "
                    f"normalized active ingredient ({ingredient}). This may be "
                    "a duplicate; verify the products and intended schedule."
                ),
                severity="unknown",
                confidence="limited",
                recommended_review=(
                    "Confirm both product ingredients, strengths, and intended "
                    "schedule with a qualified healthcare professional."
                ),
                missing_information=[
                    "Product and dosage-form confirmation",
                    "Intended total dose and schedule",
                ],
            )
        )

    eligible_for_allergy_review = [
        medication
        for medication in normalized_medications
        if medication.status in {"current", "prescribed", "recommended_change"}
    ]
    allergies = [
        normalize_term(allergy)
        for allergy in patient_data.get("allergies", [])
        if allergy
    ]
    for medication in eligible_for_allergy_review:
        medication_terms = {
            normalize_term(medication.original_name),
            normalize_term(medication.normalized_name or ""),
            normalize_term(medication.active_ingredient or ""),
        } - {""}
        matched_allergies = medication_terms.intersection(allergies)
        for allergy in sorted(matched_allergies):
            risks.append(
                PotentialRisk(
                    risk_type="possible_allergy_name_match",
                    medications=[medication.original_name],
                    possible_effect=(
                        "A medication name or recorded ingredient exactly matches "
                        "an allergy entry. This text match does not establish a "
                        "clinical cross-reaction."
                    ),
                    severity="unknown",
                    patient_specific_factors=[f"Recorded allergy: {allergy}"],
                    confidence="limited",
                    recommended_review=(
                        "Verify the allergen, reaction history, and exact product "
                        "ingredients with a qualified healthcare professional."
                    ),
                    missing_information=[
                        "Reaction and its severity",
                        "Confirmation of the ingredient relationship",
                    ],
                )
            )

    for medication in normalized_medications:
        if medication.status not in STATUS_REVIEW:
            continue
        risks.append(
            PotentialRisk(
                risk_type="medication_status_review",
                medications=[medication.original_name],
                possible_effect=STATUS_REVIEW[medication.status],
                severity="unknown",
                confidence="limited",
                recommended_review=(
                    "Confirm whether this medicine is currently being taken and "
                    "reconcile the prescribed plan with the patient's report."
                ),
                missing_information=[
                    "Actual current use",
                    "Date and details of any medication change",
                ],
            )
        )

    current_name_aliases = {
        normalize_term(name): medication.original_name
        for medication in current_medications
        for name in (
            medication.original_name,
            medication.normalized_name or "",
            medication.active_ingredient or "",
        )
        if name
    }
    for raw_item in evidence_items:
        evidence = EvidenceItem.model_validate(raw_item)
        if evidence.evidence_type == "drug_label_dosage":
            continue
        subject_name = normalize_term(evidence.subject_medication)
        original_name = current_name_aliases.get(subject_name)
        if original_name is None:
            continue

        risks.append(
            PotentialRisk(
                risk_type="drug_label_warning",
                medications=[original_name],
                possible_effect=(
                    "The cited product label contains this warning text. It is "
                    "label information for one medicine, not proof of an "
                    "interaction between two medicines."
                ),
                severity="unknown",
                evidence=[evidence],
                patient_specific_factors=patient_data.get("conditions", []),
                confidence="limited",
                recommended_review=(
                    "Review the cited label section for relevance to this patient "
                    "with a qualified healthcare professional."
                ),
                missing_information=[
                    "Whether the label applies to the exact product",
                    "Clinical context and current treatment plan",
                ],
            )
        )

    return risks


def normalize_term(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())
