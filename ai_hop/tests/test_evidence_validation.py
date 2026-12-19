from ai.evidence_validation import validate_evidence


def valid_evidence():
    return {
        "source": "DailyMed",
        "subject_medication": "medicine a",
        "url": "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=abc",
        "description": "Warnings: label text.",
        "identifier": "abc",
        "evidence_type": "drug_label_warning",
    }


def test_valid_evidence_is_typed_and_timestamped():
    evidence, errors = validate_evidence([valid_evidence()])

    assert not errors
    assert evidence[0].source == "DailyMed"
    assert evidence[0].retrieved_at is not None


def test_evidence_from_unapproved_host_is_rejected():
    item = valid_evidence()
    item["url"] = "https://example.com/fake-label"

    evidence, errors = validate_evidence([item])

    assert evidence == []
    assert errors == ["Evidence item 1 failed schema validation."]


def test_evidence_with_unknown_type_is_rejected():
    item = valid_evidence()
    item["evidence_type"] = "drug_drug_interaction"

    evidence, errors = validate_evidence([item])

    assert evidence == []
    assert errors
