import json
import re
import xml.etree.ElementTree as ET
from urllib.parse import urlencode

import requests

from ai.evidence_validation import validate_evidence


DAILYMED_BASE_URL = "https://dailymed.nlm.nih.gov/dailymed/services/v2"
OPENFDA_LABEL_URL = "https://api.fda.gov/drug/label.json"
DAILYMED_SECTIONS = {
    "34068-4": ("drug_label_dosage", "Dosage and Administration"),
    "34073-7": ("drug_label_interaction_text", "Drug Interactions"),
    "34071-1": ("drug_label_warning", "Warnings"),
    "34070-3": ("drug_label_contraindication", "Contraindications"),
    "34066-1": ("drug_label_boxed_warning", "Boxed Warning"),
}
OPENFDA_SECTIONS = {
    "dosage_and_administration": (
        "drug_label_dosage",
        "Dosage and Administration",
    ),
    "drug_interactions": ("drug_label_interaction_text", "Drug Interactions"),
    "warnings": ("drug_label_warning", "Warnings"),
    "contraindications": ("drug_label_contraindication", "Contraindications"),
    "boxed_warning": ("drug_label_boxed_warning", "Boxed Warning"),
}
MAX_SECTION_CHARS = 2000


def retrieve_evidence(normalized_medications: list) -> dict:
    evidence_items = []
    dailymed_results = []
    openfda_results = []
    errors = []

    eligible = [
        medication
        for medication in normalized_medications
        if medication.status == "current"
    ]

    for medication in eligible:
        dailymed_items, status, source_errors = retrieve_dailymed(medication)
        evidence_items.extend(dailymed_items)
        dailymed_results.append(status)
        errors.extend(source_errors)

        openfda_items, status, source_errors = retrieve_openfda_label(medication)
        evidence_items.extend(openfda_items)
        openfda_results.append(status)
        errors.extend(source_errors)

    source_status = {
        "DailyMed": combine_source_statuses(dailymed_results),
        "openFDA": combine_source_statuses(openfda_results),
        "DrugCentral": "not_integrated",
    }

    if not eligible:
        retrieval_status = "not_requested"
    else:
        attempted_statuses = [*dailymed_results, *openfda_results]
        successes = sum(status in {"success", "no_match"} for status in attempted_statuses)
        failures = sum(status == "unavailable" for status in attempted_statuses)
        if failures == 0:
            retrieval_status = "completed"
        elif successes:
            retrieval_status = "partial"
        else:
            retrieval_status = "unavailable"

    validated_evidence, validation_errors = validate_evidence(evidence_items)
    errors.extend(validation_errors)
    if validation_errors and retrieval_status == "completed":
        retrieval_status = "partial"

    sources_used = sorted({item.source for item in validated_evidence})
    return {
        "evidence": [
            item.model_dump(mode="json")
            for item in validated_evidence
        ],
        "sources_used": sources_used,
        "source_status": source_status,
        "status": retrieval_status,
        "interaction_check_status": "unavailable",
        "errors": errors,
    }


def retrieve_dailymed(medication) -> tuple[list[dict], str, list[str]]:
    name = medication.normalized_name or medication.original_name
    params = {"pagesize": 1, "page": 1}
    if medication.rx_cui and medication.match_type in {
        "clinical_drug",
        "branded_drug",
        "generic_pack",
        "branded_pack",
    }:
        params["rxcui"] = medication.rx_cui
    else:
        params["drug_name"] = name

    try:
        response = requests.get(
            f"{DAILYMED_BASE_URL}/spls.json",
            params=params,
            timeout=20,
        )
        if response.status_code == 404:
            return [], "no_match", []
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        return [], "unavailable", [f"DailyMed request failed ({type(exc).__name__})."]

    records = data.get("data") if isinstance(data, dict) else None
    if not isinstance(records, list):
        return [], "unavailable", ["DailyMed returned an invalid response shape."]
    if not records:
        return [], "no_match", []

    evidence = []
    errors = []
    successful_labels = 0
    for record in records[:1]:
        if not isinstance(record, dict):
            continue
        set_id = record.get("setid")
        if not isinstance(set_id, str) or not re.fullmatch(r"[a-fA-F0-9-]{8,64}", set_id):
            errors.append("DailyMed returned a label without a valid set ID.")
            continue
        label_url = f"{DAILYMED_BASE_URL}/spls/{set_id}.xml"
        try:
            label_response = requests.get(label_url, timeout=20)
            label_response.raise_for_status()
            root = ET.fromstring(label_response.content)
        except (requests.RequestException, ET.ParseError, ValueError) as exc:
            errors.append(f"DailyMed label fetch failed ({type(exc).__name__}).")
            continue

        successful_labels += 1
        label_page = (
            "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?"
            f"setid={set_id}"
        )
        evidence.extend(
            parse_dailymed_sections(root, label_page, set_id, name)
        )

    if successful_labels:
        return evidence, "success", errors
    return [], "unavailable", errors or ["DailyMed returned no usable label."]


def parse_dailymed_sections(
    root: ET.Element,
    label_url: str,
    set_id: str,
    subject_medication: str,
) -> list[dict]:
    evidence = []
    for section in root.findall(".//{*}section"):
        code = section.find("./{*}code")
        if code is None or code.get("code") not in DAILYMED_SECTIONS:
            continue
        section_text = section.find("./{*}text")
        if section_text is None:
            continue
        description_text = " ".join(" ".join(section_text.itertext()).split())
        if not description_text:
            continue

        evidence_type, section_title = DAILYMED_SECTIONS[code.get("code")]
        evidence.append(
            {
                "source": "DailyMed",
                "subject_medication": subject_medication,
                "url": label_url,
                "description": (
                    f"{section_title}: {description_text[:MAX_SECTION_CHARS]}"
                ),
                "identifier": set_id,
                "evidence_type": evidence_type,
            }
        )
    return evidence


def retrieve_openfda_label(medication) -> tuple[list[dict], str, list[str]]:
    name = medication.normalized_name or medication.original_name
    if (
        medication.rx_cui
        and medication.rx_cui.isdigit()
        and medication.match_type in {
            "clinical_drug",
            "branded_drug",
            "generic_pack",
            "branded_pack",
        }
    ):
        search = f"openfda.rxcui:{medication.rx_cui}"
    else:
        quoted_name = json.dumps(name)
        search = (
            f"(openfda.generic_name:{quoted_name} "
            f"OR openfda.brand_name:{quoted_name})"
        )
    params = {"search": search, "limit": 1}

    try:
        response = requests.get(OPENFDA_LABEL_URL, params=params, timeout=20)
        if response.status_code == 404:
            return [], "no_match", []
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        return [], "unavailable", [f"openFDA request failed ({type(exc).__name__})."]

    records = data.get("results") if isinstance(data, dict) else None
    if not isinstance(records, list):
        return [], "unavailable", ["openFDA returned an invalid response shape."]
    if not records:
        return [], "no_match", []

    evidence = []
    for record in records[:1]:
        if not isinstance(record, dict):
            continue
        set_id = record.get("set_id")
        url = (
            f"{OPENFDA_LABEL_URL}?{urlencode({'search': f'set_id:{set_id}'})}"
            if isinstance(set_id, str) and set_id
            else f"{OPENFDA_LABEL_URL}?{urlencode(params)}"
        )
        for field, (evidence_type, section_title) in OPENFDA_SECTIONS.items():
            contents = record.get(field)
            if not isinstance(contents, list):
                continue
            text = " ".join(str(item) for item in contents if item)
            if not text.strip():
                continue
            evidence.append(
                {
                    "source": "openFDA",
                    "subject_medication": name,
                    "url": url,
                    "description": f"{section_title}: {text[:MAX_SECTION_CHARS]}",
                    "identifier": set_id,
                    "evidence_type": evidence_type,
                }
            )
    return evidence, "success", []


def combine_source_statuses(statuses: list[str]) -> str:
    if not statuses:
        return "not_requested"
    if "unavailable" in statuses and any(
        status in {"success", "no_match"} for status in statuses
    ):
        return "partial"
    if all(status == "unavailable" for status in statuses):
        return "unavailable"
    if "success" in statuses:
        return "success"
    if "no_match" in statuses:
        return "no_match"
    return "unavailable"
