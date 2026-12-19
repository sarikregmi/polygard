import requests

from ai.medication_normalizer import NormalizedMedication
from ai.retrieval import retrieve_evidence, retrieve_openfda_label


class FakeResponse:
    def __init__(self, *, data=None, content=b"", status_code=200):
        self._data = data
        self.content = content
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError()

    def json(self):
        return self._data


def current_medication(name="medicine a", **kwargs):
    status = kwargs.pop("status", "current")
    return NormalizedMedication(
        original_name=name,
        normalized_name=name,
        status=status,
        normalization_status="unmatched",
        **kwargs,
    )


def test_daily_med_and_openfda_retrieve_sections_not_titles(monkeypatch):
    set_id = "1efe378e-fee1-4ae9-8ea5-0fe2265fe2d8"
    label_xml = f"""<?xml version="1.0"?>
    <document xmlns="urn:hl7-org:v3">
      <section>
        <code code="34068-4" />
        <title>Dosage and Administration</title>
        <text><paragraph>Use the exact product label as a reference.</paragraph></text>
      </section>
      <section>
        <code code="34073-7" />
        <title>Drug Interactions</title>
        <text><paragraph>Discuss concomitant medicines with a clinician.</paragraph></text>
      </section>
      <section>
        <code code="34071-1" />
        <title>Warnings and Precautions</title>
        <text><paragraph>Monitor for the listed warning.</paragraph></text>
      </section>
    </document>""".encode()

    def fake_get(url, **kwargs):
        if "dailymed" in url and url.endswith("/spls.json"):
            return FakeResponse(data={"data": [{"setid": set_id, "title": "Title"}]})
        if "dailymed" in url and url.endswith(".xml"):
            return FakeResponse(content=label_xml)
        if url == "https://api.fda.gov/drug/label.json":
            return FakeResponse(
                data={
                    "results": [
                        {
                            "set_id": "fda-set",
                            "dosage_and_administration": ["FDA dosage reference section."],
                            "drug_interactions": ["Label interaction section."],
                            "warnings": ["Label warning section."],
                        }
                    ]
                }
            )
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr("ai.retrieval.requests.get", fake_get)

    result = retrieve_evidence([current_medication()])

    assert result["status"] == "completed"
    assert result["interaction_check_status"] == "unavailable"
    assert result["source_status"]["DailyMed"] == "success"
    assert result["source_status"]["openFDA"] == "success"
    assert any("concomitant medicines" in item["description"] for item in result["evidence"])
    assert any(item["source"] == "openFDA" for item in result["evidence"])
    dosage_references = [
        item
        for item in result["evidence"]
        if item["evidence_type"] == "drug_label_dosage"
    ]
    assert len(dosage_references) == 2
    assert {item["source"] for item in dosage_references} == {"DailyMed", "openFDA"}
    assert all(item["subject_medication"] == "medicine a" for item in result["evidence"])
    assert "RxNav drug interaction API" not in result["sources_used"]


def test_retrieval_failure_is_explicit_and_not_a_negative_check(monkeypatch):
    def failed_request(*args, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr("ai.retrieval.requests.get", failed_request)

    result = retrieve_evidence([current_medication()])

    assert result["status"] == "unavailable"
    assert result["interaction_check_status"] == "unavailable"
    assert result["source_status"]["DailyMed"] == "unavailable"
    assert result["source_status"]["openFDA"] == "unavailable"
    assert result["evidence"] == []
    assert len(result["errors"]) == 2


def test_previous_medicines_are_not_retrieved(monkeypatch):
    def unexpected_request(*args, **kwargs):
        raise AssertionError("Previous medicine should not be queried")

    monkeypatch.setattr("ai.retrieval.requests.get", unexpected_request)
    medication = current_medication(status="previous")

    result = retrieve_evidence([medication])

    assert result["status"] == "not_requested"
    assert result["source_status"]["DailyMed"] == "not_requested"
    assert result["evidence"] == []


def test_openfda_404_means_no_label_match_not_no_interaction(monkeypatch):
    monkeypatch.setattr(
        "ai.retrieval.requests.get",
        lambda *args, **kwargs: FakeResponse(status_code=404),
    )

    items, status, errors = retrieve_openfda_label(current_medication())

    assert items == []
    assert status == "no_match"
    assert not errors
