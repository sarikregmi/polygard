import json
import os
from pathlib import Path
from typing import Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError

from ai.extraction import ExtractionResult, validate_extraction_trace


T = TypeVar("T", bound=BaseModel)
MAX_TRANSCRIPT_LENGTH = 20_000


def read_extraction_prompt() -> str:
    return (
        Path(__file__).resolve().parents[1] / "prompts" / "extraction.txt"
    ).read_text(encoding="utf-8")


def extract_with_llm(
    text: str,
    response_model: Type[T],
) -> tuple[Optional[T], list[str]]:
    if len(text) > MAX_TRANSCRIPT_LENGTH:
        return None, [
            f"Transcript exceeds the {MAX_TRANSCRIPT_LENGTH}-character extraction limit."
        ]

    prompt = f"{read_extraction_prompt()}\n\nPATIENT TEXT:\n{text}"
    google_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")

    if google_key:
        try:
            from google import genai
            from google.genai import errors
        except ImportError:
            return None, ["Google GenAI client is not installed."]
        try:
            client = genai.Client(
                api_key=google_key,
                http_options={"timeout": 30_000},
            )
            response = client.models.generate_content(
                model=os.getenv("GOOGLE_MODEL", "gemini-2.5-flash"),
                contents=prompt,
            )
        except (errors.APIError, OSError, TimeoutError) as exc:
            return None, [f"LLM request failed ({type(exc).__name__})."]
        return parse_extraction_response(
            getattr(response, "text", None),
            text,
            response_model,
        )

    if openai_key:
        try:
            from openai import APIError, OpenAI
        except ImportError:
            return None, ["OpenAI client is not installed."]
        try:
            client = OpenAI(api_key=openai_key, timeout=30.0)
            response = client.responses.create(
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                input=prompt,
            )
        except (APIError, OSError, TimeoutError) as exc:
            return None, [f"LLM request failed ({type(exc).__name__})."]
        return parse_extraction_response(
            getattr(response, "output_text", None),
            text,
            response_model,
        )

    return None, [
        "LLM extraction was not run because GOOGLE_API_KEY, GEMINI_API_KEY, "
        "or OPENAI_API_KEY is not configured."
    ]


def parse_extraction_response(
    response_text: object,
    transcript: str,
    response_model: Type[T],
) -> tuple[Optional[T], list[str]]:
    if not isinstance(response_text, str) or not response_text.strip():
        return None, ["LLM returned an empty response."]

    try:
        parsed = json.loads(response_text)
    except json.JSONDecodeError:
        return None, ["LLM returned invalid JSON; extracted data was not used."]

    try:
        result = response_model.model_validate(parsed)
    except ValidationError:
        return None, [
            "LLM response did not match the required extraction schema."
        ]

    if isinstance(result, ExtractionResult):
        try:
            validate_extraction_trace(result, transcript)
        except ValueError as exc:
            return None, [f"LLM extraction failed trace validation: {exc}."]

    return result, []
