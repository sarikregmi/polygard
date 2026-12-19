import pytest
from pydantic import ValidationError

from ai.extraction import ExtractionResult
from ai.extraction import validate_extraction_trace
from ai.llm_client import extract_with_llm, parse_extraction_response


def test_extraction_result_accepts_explicit_empty_values():
    result = ExtractionResult.model_validate(
        {
            "medications": [],
            "symptoms": [],
            "allergies": [],
            "conditions": [],
            "lab_results": {},
            "adverse_effect_mentions": [],
            "uncertainties": [],
        }
    )

    assert result.medications == []
    assert result.lab_results == {}


def test_extraction_rejects_unknown_status():
    with pytest.raises(ValidationError):
        ExtractionResult.model_validate(
            {
                "medications": [
                    {"name": "aspirin", "status": "not_a_real_status"}
                ]
            }
        )


def test_extraction_requires_transcript_quotes_for_every_finding():
    result = ExtractionResult.model_validate(
        {
            "medications": [
                {"name": "aspirin", "status": "current"}
            ],
            "findings": [
                {
                    "category": "medication",
                    "value": "aspirin",
                    "source_quote": "I take aspirin every morning.",
                    "speaker": "patient",
                    "confidence": "high",
                }
            ],
        }
    )

    validate_extraction_trace(result, "Patient: I take aspirin every morning.")

    with pytest.raises(ValueError, match="quote is not in the transcript"):
        validate_extraction_trace(result, "Patient says they take another medicine.")

    mismatched_finding = result.model_copy(
        update={
            "findings": [
                result.findings[0].model_copy(
                    update={"source_quote": "I take warfarin every morning."}
                )
            ]
        }
    )
    with pytest.raises(ValueError, match="not supported by its quote"):
        validate_extraction_trace(
            mismatched_finding,
            "I take warfarin every morning.",
        )


def test_empty_and_invalid_llm_responses_are_reported():
    empty, empty_errors = parse_extraction_response(
        "  ",
        "fictional transcript",
        ExtractionResult,
    )
    invalid, invalid_errors = parse_extraction_response(
        "{not json}",
        "fictional transcript",
        ExtractionResult,
    )

    assert empty is None
    assert "empty response" in empty_errors[0]
    assert invalid is None
    assert "invalid JSON" in invalid_errors[0]


def test_valid_extraction_requires_and_keeps_source_quote():
    response = (
        '{"medications":[{"name":"aspirin","status":"current"}],'
        '"findings":[{"category":"medication","value":"aspirin",'
        '"source_quote":"I take aspirin every morning.",'
        '"speaker":"patient","confidence":"high"}]}'
    )

    result, errors = parse_extraction_response(
        response,
        "I take aspirin every morning.",
        ExtractionResult,
    )

    assert not errors
    assert result is not None
    assert result.medications[0].name == "aspirin"
    assert result.findings[0].source_quote == "I take aspirin every morning."


def test_extracted_age_requires_a_verbatim_supporting_quote():
    result = ExtractionResult.model_validate(
        {
            "age": 72,
            "findings": [
                {
                    "category": "demographic",
                    "value": "72",
                    "source_quote": "I am 72 years old.",
                    "speaker": "patient",
                    "confidence": "high",
                }
            ],
        }
    )

    validate_extraction_trace(result, "I am 72 years old.")


def test_llm_timeout_is_reported_without_patient_text(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-only-key")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def timeout_client(**kwargs):
        raise TimeoutError("simulated timeout")

    monkeypatch.setattr("google.genai.Client", timeout_client)

    result, errors = extract_with_llm(
        "Fictional patient takes aspirin.",
        ExtractionResult,
    )

    assert result is None
    assert "TimeoutError" in errors[0]
    assert "Fictional patient" not in errors[0]


def test_no_llm_key_returns_uncertainty(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    result, uncertainties = extract_with_llm(
        "Fictional patient takes aspirin.",
        ExtractionResult,
    )

    assert result is None
    assert uncertainties
    assert "not configured" in uncertainties[0]
