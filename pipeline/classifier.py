"""LLM-based message classifier with JSON validation."""

import json
import logging
import re

from pipeline.llm_client import call_llm
from pipeline.prompts import TRIAGE_SYSTEM_PROMPT, build_triage_prompt

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = {
    "category": str,
    "priority": str,
    "confidence_score": (int, float),
    "core_issue": str,
    "identifiers": list,
    "urgency_signal": str,
    "summary": str,
}

VALID_CATEGORIES = {
    "Bug Report", "Feature Request", "Billing Issue",
    "Technical Question", "Incident/Outage",
}
VALID_PRIORITIES = {"Low", "Medium", "High"}
VALID_URGENCY = {"Low", "Medium", "High"}


class ClassificationError(Exception):
    """Raised when classification fails after retries."""

    def __init__(self, message: str, raw_response: str = ""):
        super().__init__(message)
        self.raw_response = raw_response


def _strip_fences(text: str) -> str:
    """Remove markdown code fences if the LLM wraps its JSON."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _parse_and_validate(raw: str) -> dict:
    """Parse JSON and validate all required fields."""
    cleaned = _strip_fences(raw)
    data = json.loads(cleaned)

    missing = [f for f in REQUIRED_FIELDS if f not in data]
    if missing:
        raise ValueError(f"Missing required fields: {missing}")

    for field, expected_type in REQUIRED_FIELDS.items():
        if not isinstance(data[field], expected_type):
            raise ValueError(
                f"Field '{field}' has wrong type: "
                f"expected {expected_type}, got {type(data[field])}"
            )

    if data["category"] not in VALID_CATEGORIES:
        raise ValueError(f"Invalid category: {data['category']}")
    if data["priority"] not in VALID_PRIORITIES:
        raise ValueError(f"Invalid priority: {data['priority']}")
    if data["urgency_signal"] not in VALID_URGENCY:
        raise ValueError(f"Invalid urgency_signal: {data['urgency_signal']}")
    if not 0.0 <= data["confidence_score"] <= 1.0:
        raise ValueError(
            f"confidence_score out of range: {data['confidence_score']}"
        )

    return data


def classify(source: str, message: str) -> dict:
    """Classify a support message using the LLM.

    Makes one attempt, and if parsing/validation fails, retries once.
    Raises ClassificationError on final failure.
    """
    user_prompt = build_triage_prompt(source, message)
    last_raw = ""

    for attempt in range(1, 3):  # max 2 attempts
        try:
            raw = call_llm(user_prompt, TRIAGE_SYSTEM_PROMPT)
            last_raw = raw
            logger.debug("LLM response (attempt %d): %s", attempt, raw)
            return _parse_and_validate(raw)

        except (json.JSONDecodeError, ValueError) as e:
            logger.warning(
                "Parse/validation error (attempt %d): %s", attempt, e
            )
            if attempt == 2:
                raise ClassificationError(
                    f"Classification failed after 2 attempts: {e}",
                    raw_response=last_raw,
                ) from e

    raise ClassificationError("Unexpected retry loop exit", raw_response=last_raw)
