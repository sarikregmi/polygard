import json
import os
from typing import Any, Literal

import config  # noqa: F401 - loads the local .env file
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class ReviewMedication(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    dosage: str | None = Field(default=None, max_length=50)
    frequency: str | None = Field(default=None, max_length=100)
    route: str | None = Field(default=None, max_length=50)


class DDInterFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    medications: list[str] = Field(min_length=2, max_length=2)
    levels: list[Literal["Minor", "Moderate", "Major", "Unknown"]] = Field(
        default_factory=list,
        max_length=10,
    )


class IngredientMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    medication: str = Field(min_length=1, max_length=100)
    compound: str | None = Field(default=None, max_length=100)
    status: Literal["matched", "unmatched", "ambiguous"]


class MedicationReviewContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    age: int | None = Field(default=None, ge=0, le=120)
    sex: str | None = Field(default=None, max_length=20)
    weight_kg: float | None = Field(default=None, gt=0, le=500)
    conditions: list[str] = Field(default_factory=list, max_length=50)
    allergies: list[str] = Field(default_factory=list, max_length=50)
    allergy_history_status: Literal["unknown", "none_known", "reported"] = "unknown"
    gastrointestinal_bleeding_or_ulcer_status: Literal[
        "unknown", "none_known", "reported"
    ] = "unknown"
    pregnancy_status: Literal[
        "unknown",
        "not_pregnant",
        "possibly_pregnant",
        "pregnant",
    ] = "unknown"
    breastfeeding_status: Literal[
        "unknown",
        "not_breastfeeding",
        "breastfeeding",
    ] = "unknown"
    lab_results: dict[str, str] = Field(default_factory=dict)
    medications: list[ReviewMedication] = Field(default_factory=list)
    ingredient_mappings: list[IngredientMapping] = Field(default_factory=list)
    ddinter_check_status: Literal[
        "not_requested", "completed", "incomplete", "unavailable"
    ] = "not_requested"
    ddinter_pair_count: int = Field(default=0, ge=0)
    ddinter_findings: list[DDInterFinding] = Field(default_factory=list)


class MedicationConcern(BaseModel):
    medications: list[str] = Field(default_factory=list, max_length=10)
    compounds: list[str] = Field(default_factory=list, max_length=10)
    concern: str = Field(max_length=1000)
    clinician_check: str = Field(max_length=500)


class RiskReviewSection(BaseModel):
    assessment: str = Field(max_length=1000)
    concerns: list[MedicationConcern] = Field(default_factory=list, max_length=10)


class PolypharmacyAssessment(BaseModel):
    status: Literal[
        "potential_concern",
        "no_specific_concern",
        "not_assessable",
    ]
    assessment: str = Field(max_length=1000)
    clinician_check: str = Field(max_length=500)


class GeminiMedicationReview(BaseModel):
    general_risks: RiskReviewSection
    condition_specific_risks: RiskReviewSection
    polypharmacy_assessment: PolypharmacyAssessment


class MedicationReviewNotConfigured(RuntimeError):
    pass


class MedicationReviewUnavailable(RuntimeError):
    pass


class InvalidMedicationReview(RuntimeError):
    pass


def selected_model() -> str:
    return os.getenv("GOOGLE_MODEL", "gemini-2.5-flash")


def create_gemini_client(api_key: str):
    from google import genai

    return genai.Client(
        api_key=api_key,
        http_options={"timeout": 30_000},
    )


def add_verified_compounds(
    review: GeminiMedicationReview,
    ingredient_mappings: list[IngredientMapping],
) -> GeminiMedicationReview:
    compounds_by_medication = {
        mapping.medication.casefold(): mapping.compound
        for mapping in ingredient_mappings
        if mapping.status == "matched" and mapping.compound
    }

    for section in (
        review.general_risks,
        review.condition_specific_risks,
    ):
        for concern in section.concerns:
            compounds = []
            for medication in concern.medications:
                compound = compounds_by_medication.get(medication.casefold())
                if compound and compound not in compounds:
                    compounds.append(compound)
            concern.compounds = compounds

    return review


def review_medications(clinical_context: dict[str, Any]) -> GeminiMedicationReview:
    context = MedicationReviewContext.model_validate(clinical_context)
    api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise MedicationReviewNotConfigured

    if not context.medications:
        raise ValueError("At least one medication is required")

    prompt = (
        "You are a medication-safety support assistant for a fictional "
        "hackathon demo. Return exactly three concise reviews: "
        "general_risks describes well-established potential harms in a typical "
        "patient; condition_specific_risks describes potential harms related "
        "only to conditions listed in the supplied context. If conditions is "
        "empty, say no condition-specific conclusion can be made from the "
        "recorded conditions; do not imply there is no risk. "
        "polypharmacy_assessment evaluates possible inappropriate duplication, "
        "overlapping therapy, or interaction burden. Do not infer harm or "
        "safety with certainty. There is no universal medication-count rule: "
        "do not call a regimen inappropriate based only on its number of "
        "medicines. The goal is clinician-led medication reconciliation, not "
        "discontinuation. Review only the supplied medication, clinical, "
        "ingredient-mapping, and DDInter context. Explain any supplied "
        "DDInter pair and level, but "
        "state that a database match does not establish patient-specific "
        "relevance; a DDInter level is not a patient-specific severity "
        "assessment. The supplied DDInter data has no mechanism or management "
        "details, so do not invent them. Provide possible concerns and one "
        "clinician check for each. Only report an exact compound when its "
        "ingredient_mappings entry has status matched; copy that mapping "
        "exactly. Otherwise return an empty compounds list and do not guess "
        "from a brand or medicine name. Do not include missing-information "
        "lists, questions, or requests for more data; do not claim unknown "
        "context is normal. "
        "Do not diagnose, prescribe, or suggest starting, stopping, or changing "
        "a medicine or dose. Do not claim that the list is safe or unsafe, do "
        "not treat an unlisted pair as safe, and do not invent sources or "
        "patient facts. If a category cannot be assessed, state that briefly "
        "in its assessment rather than listing missing data. "
        "Return only data matching the requested JSON schema.\n\n"
        "Limited clinical context with direct identifiers omitted:\n"
        f"{json.dumps(context.model_dump(mode='json', exclude_none=True))}"
    )

    try:
        from google.genai import errors
    except ImportError as error:
        raise MedicationReviewUnavailable from error

    try:
        client = create_gemini_client(api_key)
        response = client.models.generate_content(
            model=selected_model(),
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": GeminiMedicationReview,
            },
        )
    except ImportError as error:
        raise MedicationReviewUnavailable from error
    except (errors.APIError, OSError, TimeoutError) as error:
        raise MedicationReviewUnavailable from error

    try:
        review = GeminiMedicationReview.model_validate_json(response.text)
        return add_verified_compounds(review, context.ingredient_mappings)
    except (ValidationError, TypeError, ValueError) as error:
        raise InvalidMedicationReview from error
