from schemas.patient import PatientInput
from schemas.patient_context import PatientContextAssessment


KIDNEY_LAB_NAMES = {
    "creatinine",
    "serumcreatinine",
    "egfr",
    "estimatedgfr",
}
LIVER_LAB_NAMES = {
    "alt",
    "alanineaminotransferase",
    "ast",
    "aspartateaminotransferase",
    "bilirubin",
    "totalbilirubin",
}
KIDNEY_TERMS = ("kidney", "renal", "nephro", "ckd")
LIVER_TERMS = ("liver", "hepatic", "cirrhosis", "hepatitis")


def assess_patient_context(
    patient: PatientInput,
    normalized_medications: list,
) -> list[PatientContextAssessment]:
    assessments = [
        _allergy_assessment(patient),
        _age_weight_assessment(patient),
        _organ_assessment(
            domain="kidney",
            patient=patient,
            lab_names=KIDNEY_LAB_NAMES,
            condition_terms=KIDNEY_TERMS,
        ),
        _organ_assessment(
            domain="liver",
            patient=patient,
            lab_names=LIVER_LAB_NAMES,
            condition_terms=LIVER_TERMS,
        ),
        _condition_assessment(patient),
        _pregnancy_lactation_assessment(patient),
        _dosage_assessment(normalized_medications),
    ]
    return assessments


def _allergy_assessment(
    patient: PatientInput,
) -> PatientContextAssessment:
    if patient.allergy_history_status == "unknown":
        return PatientContextAssessment(
            domain="allergy",
            status="information_missing",
            message=(
                "Allergy history is unknown. The prototype only compares exact "
                "normalized names and does not assess cross-reactivity."
            ),
            missing_information=["Confirmed allergy history and reactions"],
        )
    return PatientContextAssessment(
        domain="allergy",
        status="provided_not_interpreted",
        message=(
            "Allergy history was reported. Exact normalized name matches may be "
            "flagged, but cross-reactivity and clinical significance are not "
            "evaluated."
        ),
    )


def _age_weight_assessment(
    patient: PatientInput,
) -> PatientContextAssessment:
    missing = []
    if patient.age is None:
        missing.append("Patient age")
    if patient.weight_kg is None:
        missing.append("Patient weight (kg), if relevant")
    if missing:
        return PatientContextAssessment(
            domain="age_weight",
            status="information_missing",
            message=(
                "Age- and weight-dependent medication rules are not "
                "implemented; missing context cannot be assessed."
            ),
            missing_information=missing,
        )
    return PatientContextAssessment(
        domain="age_weight",
        status="provided_not_interpreted",
        message=(
            "Age and weight were supplied but are not compared against "
            "validated medication-specific rules."
        ),
    )


def _organ_assessment(
    domain: str,
    patient: PatientInput,
    lab_names: set[str],
    condition_terms: tuple[str, ...],
) -> PatientContextAssessment:
    reported_labs = [
        name
        for name in patient.lab_results
        if normalize_context_term(name) in lab_names
    ]
    reported_conditions = [
        condition
        for condition in patient.conditions
        if any(
            term in normalize_context_term(condition)
            for term in condition_terms
        )
    ]
    if not reported_labs and not reported_conditions:
        organ_name = "kidney" if domain == "kidney" else "liver"
        return PatientContextAssessment(
            domain=domain,
            status="information_missing",
            message=(
                f"No {organ_name}-related history or recognized laboratory "
                "result was supplied. The prototype cannot determine whether "
                "testing is clinically indicated."
            ),
            missing_information=[
                f"Relevant {organ_name} history and laboratory results, if applicable"
            ],
        )
    return PatientContextAssessment(
        domain=domain,
        status="provided_not_interpreted",
        message=(
            "Related history or laboratory values were supplied but are not "
            "interpreted; no organ-function or medication-adjustment rules are "
            "implemented."
        ),
    )


def _condition_assessment(
    patient: PatientInput,
) -> PatientContextAssessment:
    if not patient.conditions:
        return PatientContextAssessment(
            domain="conditions",
            status="information_missing",
            message=(
                "No medical conditions were supplied; condition-specific "
                "medication rules are not implemented."
            ),
            missing_information=["Relevant medical conditions, if applicable"],
        )
    return PatientContextAssessment(
        domain="conditions",
        status="provided_not_interpreted",
        message=(
            "Medical conditions were supplied but are not evaluated against "
            "validated medication-specific rules."
        ),
    )


def _pregnancy_lactation_assessment(
    patient: PatientInput,
) -> PatientContextAssessment:
    statuses = {
        patient.pregnancy_status,
        patient.breastfeeding_status,
    }
    if "pregnant" in statuses or "possibly_pregnant" in statuses or (
        "breastfeeding" in statuses
    ):
        missing = []
        if patient.pregnancy_status == "unknown":
            missing.append("Pregnancy status, if relevant")
        if patient.breastfeeding_status == "unknown":
            missing.append("Breastfeeding status, if relevant")
        return PatientContextAssessment(
            domain="pregnancy_lactation",
            status="review_needed",
            message=(
                "Pregnancy or breastfeeding is reported. The prototype has no "
                "validated medication-specific pregnancy or lactation rules; "
                "obtain qualified professional review."
            ),
            missing_information=missing,
        )

    missing = []
    if patient.pregnancy_status == "unknown":
        missing.append("Pregnancy status, if relevant")
    if patient.breastfeeding_status == "unknown":
        missing.append("Breastfeeding status, if relevant")
    if missing:
        return PatientContextAssessment(
            domain="pregnancy_lactation",
            status="information_missing",
            message=(
                "Pregnancy and breastfeeding information is unknown and no "
                "medication-specific checks are implemented."
            ),
            missing_information=missing,
        )
    return PatientContextAssessment(
        domain="pregnancy_lactation",
        status="provided_not_interpreted",
        message=(
            "Pregnancy and breastfeeding statuses were reported but are not "
            "checked against medication-specific evidence."
        ),
    )


def _dosage_assessment(
    normalized_medications: list,
) -> PatientContextAssessment:
    current = [
        medication
        for medication in normalized_medications
        if medication.status == "current"
    ]
    missing = []
    for medication in current:
        if not medication.dosage:
            missing.append(f"Dose for {medication.original_name}")
        if not medication.frequency:
            missing.append(f"Frequency for {medication.original_name}")

    if not current:
        return PatientContextAssessment(
            domain="dosage",
            status="information_missing",
            message="No confirmed current medication list is available to review.",
            missing_information=["Confirmed current medication list"],
        )
    if missing:
        return PatientContextAssessment(
            domain="dosage",
            status="information_missing",
            message=(
                "Dose or frequency details are missing for current medicines. "
                "The prototype does not compare reported doses with "
                "medication-specific references; any retrieved label sections "
                "are provided for professional review only."
            ),
            missing_information=missing,
        )
    return PatientContextAssessment(
        domain="dosage",
        status="provided_not_interpreted",
        message=(
            "Dose and frequency were supplied. Retrieved label sections, if any, "
            "are reference-only; the prototype does not compare them with the "
            "reported regimen or validate prescribing appropriateness."
        ),
    )


def normalize_context_term(value: str) -> str:
    return "".join(character for character in value.casefold() if character.isalnum())
