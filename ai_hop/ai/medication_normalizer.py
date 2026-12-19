import re
from typing import Literal

import requests
from pydantic import BaseModel, ConfigDict, Field


RXNAV_BASE_URL = "https://rxnav.nlm.nih.gov/REST"
MAX_CANDIDATES = 5
TTY_MATCH_TYPES = {
    "IN": "ingredient",
    "PIN": "precise_ingredient",
    "SCD": "clinical_drug",
    "SBD": "branded_drug",
    "GPCK": "generic_pack",
    "BPCK": "branded_pack",
}


class NormalizedMedication(BaseModel):
    model_config = ConfigDict(extra="forbid")

    original_name: str
    normalized_name: str | None = None
    rx_cui: str | None = None
    active_ingredient: str | None = None
    dosage: str | None = None
    frequency: str | None = None
    route: str | None = None
    status: str
    start_date: str | None = None
    stop_date: str | None = None
    normalization_status: str
    match_type: str | None = None
    match_confidence: Literal["high", "moderate", "low", "none"] = "none"
    candidate_names: list[str] = Field(default_factory=list)
    candidate_rx_cuis: list[str] = Field(default_factory=list)


def normalize_medication(medication: dict) -> NormalizedMedication:
    """Normalize a medication while preserving all supplied patient data."""
    original_name = medication["name"].strip()
    supplied_fields = {
        "original_name": original_name,
        "active_ingredient": medication.get("active_ingredient"),
        "dosage": medication.get("dosage"),
        "frequency": medication.get("frequency"),
        "route": medication.get("route"),
        "status": medication.get("status", "uncertain"),
        "start_date": medication.get("start_date"),
        "stop_date": medication.get("stop_date"),
    }
    url = f"{RXNAV_BASE_URL}/rxcui.json"

    try:
        response = requests.get(
            url,
            params={"name": original_name},
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError):
        return NormalizedMedication(
            **supplied_fields,
            normalization_status="unavailable",
        )

    if not isinstance(data, dict):
        return NormalizedMedication(
            **supplied_fields,
            normalization_status="unavailable",
        )

    id_group = data.get("idGroup")
    candidates = id_group.get("rxnormId", []) if isinstance(id_group, dict) else []
    if not isinstance(candidates, list):
        candidates = []
    candidate_ids = list(
        dict.fromkeys(
            str(candidate)
            for candidate in candidates
            if candidate is not None and str(candidate).strip()
        )
    )[:MAX_CANDIDATES]

    if candidates:
        candidate_details = [
            (rxcui, get_rxnav_properties(rxcui))
            for rxcui in candidate_ids
        ]

        if len(candidate_details) == 1:
            rxcui, properties = candidate_details[0]
            return build_matched_medication(
                supplied_fields,
                rxcui,
                properties,
                normalization_status="exact" if properties.get("name") else "identifier_only",
                match_confidence="high" if properties.get("name") else "moderate",
            )

        exact_matches = [
            (rxcui, properties)
            for rxcui, properties in candidate_details
            if properties.get("name")
            and normalize_name(properties["name"]) == normalize_name(original_name)
        ]
        if len(exact_matches) == 1:
            rxcui, properties = exact_matches[0]
            return build_matched_medication(
                supplied_fields,
                rxcui,
                properties,
                normalization_status="exact",
                match_confidence="high",
                candidate_names=[
                    candidate_properties["name"]
                    for _, candidate_properties in candidate_details
                    if candidate_properties.get("name")
                ],
                candidate_rx_cuis=candidate_ids,
            )

        candidate_names = list(
            dict.fromkeys(
                properties["name"]
                for _, properties in candidate_details
                if properties.get("name")
            )
        )
        return NormalizedMedication(
            **supplied_fields,
            normalization_status="ambiguous",
            match_confidence="low",
            candidate_names=candidate_names,
            candidate_rx_cuis=candidate_ids,
        )

    approximate_candidates = get_approximate_candidates(original_name)
    return NormalizedMedication(
        **supplied_fields,
        normalization_status="ambiguous" if approximate_candidates else "unmatched",
        match_confidence="low" if approximate_candidates else "none",
        candidate_names=[
            candidate["name"]
            for candidate in approximate_candidates
        ],
        candidate_rx_cuis=[
            candidate["rxcui"]
            for candidate in approximate_candidates
            if candidate.get("rxcui")
        ],
    )


def get_rxnav_name(rxcui: str) -> str | None:
    return get_rxnav_properties(rxcui).get("name")


def get_rxnav_properties(rxcui: str) -> dict[str, str | None]:
    try:
        response = requests.get(
            f"{RXNAV_BASE_URL}/rxcui/{rxcui}/properties.json",
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()
        properties = data.get("properties", {}) if isinstance(data, dict) else {}
        if not isinstance(properties, dict):
            return {}
        name = properties.get("name")
        tty = properties.get("tty")
        return {
            "name": name if isinstance(name, str) else None,
            "tty": tty if isinstance(tty, str) else None,
        }
    except (requests.RequestException, ValueError, AttributeError):
        return {}


def build_matched_medication(
    supplied_fields: dict,
    rxcui: str,
    properties: dict[str, str | None],
    normalization_status: str,
    match_confidence: Literal["high", "moderate", "low", "none"],
    candidate_names: list[str] | None = None,
    candidate_rx_cuis: list[str] | None = None,
) -> NormalizedMedication:
    name = properties.get("name")
    tty = properties.get("tty")
    match_type = TTY_MATCH_TYPES.get(tty) if tty else None
    active_ingredient = supplied_fields["active_ingredient"]

    if active_ingredient is None and tty in {"IN", "PIN"} and name:
        active_ingredient = name
    if tty in {"IN", "PIN"} and normalization_status != "identifier_only":
        normalization_status = "matched_ingredient"

    return NormalizedMedication(
        **{
            **supplied_fields,
            "active_ingredient": active_ingredient,
        },
        normalized_name=name or supplied_fields["original_name"],
        rx_cui=rxcui,
        normalization_status=normalization_status,
        match_type=match_type,
        match_confidence=match_confidence,
        candidate_names=list(dict.fromkeys(candidate_names or ([name] if name else []))),
        candidate_rx_cuis=candidate_rx_cuis or [rxcui],
    )


def normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def get_approximate_candidates(name: str) -> list[dict[str, str | None]]:
    try:
        response = requests.get(
            f"{RXNAV_BASE_URL}/approximateTerm.json",
            params={"term": name, "maxEntries": 5},
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            return []
        approximate_group = data.get("approximateGroup", {})
        if not isinstance(approximate_group, dict):
            return []
        matches = approximate_group.get("candidate", [])
        if not isinstance(matches, list):
            return []
        return [
            {
                "name": item["name"],
                "rxcui": str(item["rxcui"]) if item.get("rxcui") else None,
            }
            for item in matches
            if isinstance(item, dict)
            and isinstance(item.get("name"), str)
            and item["name"].strip()
        ]
    except (requests.RequestException, ValueError, AttributeError, TypeError):
        return []


def normalize_medications(medications: list[dict]) -> list[NormalizedMedication]:
    return [normalize_medication(medication) for medication in medications]
