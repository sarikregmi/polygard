from ai.interaction_analysis import analyze_risks
from ai.medication_normalizer import NormalizedMedication
from ai.retrieval import retrieve_evidence


def medication(name, status="current", ingredient=None):
    return NormalizedMedication(
        original_name=name,
        normalized_name=name,
        active_ingredient=ingredient,
        status=status,
        normalization_status="exact",
    )


def test_previous_medicines_do_not_create_current_duplicate_risk():
    medicines = [
        medication("Medicine A", ingredient="ingredient x"),
        medication("Medicine B", status="previous", ingredient="ingredient x"),
    ]

    risks = analyze_risks(medicines, {"allergies": []}, [])

    assert not any(risk.risk_type == "duplicate_active_ingredient" for risk in risks)


def test_uncertain_medicine_is_flagged_but_not_treated_as_current():
    medicines = [medication("Medicine A", status="uncertain")]

    risks = analyze_risks(medicines, {"allergies": []}, [])

    assert len(risks) == 1
    assert risks[0].risk_type == "medication_status_review"


def test_label_text_is_not_reported_as_a_pairwise_interaction():
    medicines = [medication("warfarin")]
    evidence = [
        {
            "source": "openFDA",
            "subject_medication": "warfarin",
            "url": "https://api.fda.gov/drug/label.json?search=set_id%3A123",
            "description": "Drug Interactions: review this product label section.",
            "identifier": "123",
            "evidence_type": "drug_label_interaction_text",
        }
    ]

    risks = analyze_risks(medicines, {"allergies": []}, evidence)

    assert risks[0].risk_type == "drug_label_warning"
    assert risks[0].evidence[0].identifier == "123"
    assert "not proof" in risks[0].possible_effect
    assert not any(risk.risk_type == "drug_drug_interaction" for risk in risks)


def test_dosage_label_reference_is_not_misclassified_as_a_risk():
    evidence = [
        {
            "source": "DailyMed",
            "subject_medication": "medicine a",
            "url": "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=abc",
            "description": "Dosage and Administration: see product labeling.",
            "identifier": "abc",
            "evidence_type": "drug_label_dosage",
        }
    ]

    risks = analyze_risks(
        [medication("medicine a")],
        {"allergies": []},
        evidence,
    )

    assert risks == []


def test_aspirin_and_warfarin_do_not_trigger_unsupported_hardcoded_rule():
    risks = analyze_risks(
        [medication("aspirin"), medication("warfarin")],
        {"allergies": [], "conditions": []},
        [],
    )

    assert risks == []


def test_no_medicine_list_does_not_call_sources_or_claim_safe(monkeypatch):
    def unexpected_request(*args, **kwargs):
        raise AssertionError("No medicines were eligible for retrieval")

    monkeypatch.setattr("ai.retrieval.requests.get", unexpected_request)

    result = retrieve_evidence(
        [medication("old medicine", status="previous")]
    )

    assert result["status"] == "not_requested"
    assert result["interaction_check_status"] == "unavailable"
