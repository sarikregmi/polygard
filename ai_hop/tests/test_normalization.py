from ai.medication_normalizer import normalize_medication


class FakeResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {"idGroup": {"rxnormId": ["5640"]}}


def test_exact_rxnorm_result(monkeypatch):
    monkeypatch.setattr(
        "ai.medication_normalizer.requests.get",
        lambda *args, **kwargs: FakeResponse(),
    )

    result = normalize_medication(
        {
            "name": "warfarin",
            "dosage": "5 mg",
            "frequency": "daily",
            "route": "oral",
            "status": "current",
        }
    )

    assert result.original_name == "warfarin"
    assert result.rx_cui == "5640"
    assert result.normalization_status in {
        "exact",
        "matched_ingredient",
        "identifier_only",
    }


def test_single_candidate_preserves_supplied_details_and_classifies_tty(monkeypatch):
    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self.data

    def fake_get(url, **kwargs):
        if url.endswith("/rxcui.json"):
            return Response({"idGroup": {"rxnormId": ["161"]}})
        return Response(
            {"properties": {"name": "acetaminophen", "tty": "IN"}}
        )

    monkeypatch.setattr("ai.medication_normalizer.requests.get", fake_get)

    result = normalize_medication(
        {
            "name": "paracetamol",
            "dosage": "500 mg",
            "frequency": "twice daily",
            "route": "oral",
            "status": "current",
        }
    )

    assert result.original_name == "paracetamol"
    assert result.normalized_name == "acetaminophen"
    assert result.rx_cui == "161"
    assert result.active_ingredient == "acetaminophen"
    assert result.match_type == "ingredient"
    assert result.match_confidence == "high"
    assert result.dosage == "500 mg"
    assert result.frequency == "twice daily"
    assert result.route == "oral"


def test_ambiguous_candidates_are_not_arbitrarily_selected(monkeypatch):
    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self.data

    def fake_get(url, **kwargs):
        if url.endswith("/rxcui.json"):
            return Response(
                {"idGroup": {"rxnormId": ["111", "222"]}}
            )
        rxcui = url.split("/rxcui/")[1].split("/")[0]
        return Response(
            {
                "properties": {
                    "name": (
                        "Medicine X 10 MG Oral Tablet"
                        if rxcui == "111"
                        else "Medicine X 20 MG Oral Tablet"
                    ),
                    "tty": "SCD",
                }
            }
        )

    monkeypatch.setattr("ai.medication_normalizer.requests.get", fake_get)

    result = normalize_medication(
        {
            "name": "Medicine X",
            "dosage": "10 mg",
            "status": "current",
        }
    )

    assert result.rx_cui is None
    assert result.normalization_status == "ambiguous"
    assert result.match_confidence == "low"
    assert result.candidate_rx_cuis == ["111", "222"]
    assert len(result.candidate_names) == 2
    assert result.dosage == "10 mg"


def test_unique_exact_candidate_wins_over_other_candidates(monkeypatch):
    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self.data

    def fake_get(url, **kwargs):
        if url.endswith("/rxcui.json"):
            return Response(
                {"idGroup": {"rxnormId": ["111", "222"]}}
            )
        rxcui = url.split("/rxcui/")[1].split("/")[0]
        candidate_name = (
            "Medicine X" if rxcui == "111" else "Medicine X 10 MG Oral Tablet"
        )
        return Response(
            {"properties": {"name": candidate_name, "tty": "IN"}}
        )

    monkeypatch.setattr("ai.medication_normalizer.requests.get", fake_get)

    result = normalize_medication({"name": "Medicine X", "status": "current"})

    assert result.rx_cui == "111"
    assert result.normalization_status == "matched_ingredient"
    assert result.candidate_rx_cuis == ["111", "222"]


def test_approximate_candidates_are_retained_without_selecting_one(monkeypatch):
    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self.data

    def fake_get(url, **kwargs):
        if url.endswith("/rxcui.json"):
            return Response({"idGroup": {}})
        return Response(
            {
                "approximateGroup": {
                    "candidate": [
                        {"name": "Medicine A 10 MG Oral Tablet", "rxcui": "111"},
                        {"name": "Medicine A 20 MG Oral Tablet", "rxcui": "222"},
                    ]
                }
            }
        )

    monkeypatch.setattr("ai.medication_normalizer.requests.get", fake_get)

    result = normalize_medication({"name": "medcine a"})

    assert result.rx_cui is None
    assert result.normalization_status == "ambiguous"
    assert result.match_confidence == "low"
    assert result.candidate_rx_cuis == ["111", "222"]
