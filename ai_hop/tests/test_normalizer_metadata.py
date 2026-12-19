import requests

from ai import medication_normalizer


def test_patient_supplied_fields_are_preserved_when_api_fails(monkeypatch):
    def failed_request(*args, **kwargs):
        raise requests.ConnectionError("API unavailable")

    monkeypatch.setattr(medication_normalizer.requests, "get", failed_request)

    result = medication_normalizer.normalize_medication(
        {
            "name": "Medicine A",
            "active_ingredient": "Ingredient A",
            "dosage": "10 mg",
            "frequency": "once daily",
            "route": "oral",
            "status": "current",
            "start_date": "2026-01-01",
            "stop_date": None,
        }
    )

    assert result.original_name == "Medicine A"
    assert result.active_ingredient == "Ingredient A"
    assert result.dosage == "10 mg"
    assert result.frequency == "once daily"
    assert result.route == "oral"
    assert result.status == "current"
    assert result.start_date == "2026-01-01"
    assert result.stop_date is None
    assert result.normalization_status == "unavailable"


def test_missing_status_defaults_to_uncertain(monkeypatch):
    def failed_request(*args, **kwargs):
        raise requests.ConnectionError("API unavailable")

    monkeypatch.setattr(medication_normalizer.requests, "get", failed_request)

    result = medication_normalizer.normalize_medication({"name": "Medicine B"})

    assert result.status == "uncertain"
    assert result.original_name == "Medicine B"


def test_invalid_api_json_is_handled_and_fields_are_preserved(monkeypatch):
    class InvalidJsonResponse:
        def raise_for_status(self):
            return None

        def json(self):
            raise ValueError("Invalid JSON")

    monkeypatch.setattr(
        medication_normalizer.requests,
        "get",
        lambda *args, **kwargs: InvalidJsonResponse(),
    )

    result = medication_normalizer.normalize_medication(
        {
            "name": "Medicine C",
            "active_ingredient": "Ingredient C",
            "dosage": "2 mg",
            "status": "previous",
        }
    )

    assert result.original_name == "Medicine C"
    assert result.active_ingredient == "Ingredient C"
    assert result.dosage == "2 mg"
    assert result.status == "previous"
    assert result.normalization_status == "unavailable"
