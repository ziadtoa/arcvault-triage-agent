"""Pure-Python routing and escalation logic. No LLM calls."""

import re
import logging

logger = logging.getLogger(__name__)

ROUTING_TABLE = {
    "Bug Report": "Engineering",
    "Incident/Outage": "Engineering",
    "Feature Request": "Product",
    "Billing Issue": "Billing",
    "Technical Question": "IT_Security",
}

ESCALATION_KEYWORDS = [
    "outage",
    "down for all users",
    "all users affected",
    "multiple users affected",
]

DOLLAR_PATTERN = re.compile(r"\$[\d,]+(?:\.\d{2})?")
DOLLAR_THRESHOLD = 500.0


def _extract_dollar_amounts(text: str) -> list[float]:
    """Extract dollar amounts from raw text."""
    amounts = []
    for match in DOLLAR_PATTERN.findall(text):
        cleaned = match.replace("$", "").replace(",", "")
        try:
            amounts.append(float(cleaned))
        except ValueError:
            continue
    return amounts


def route(classification: dict, raw_message: str) -> dict:
    """Determine destination queue and escalation status.

    Args:
        classification: Dict with category, priority, confidence_score.
        raw_message: Original message text for keyword scanning.

    Returns:
        Dict with destination_queue, escalated, escalation_reason.
    """
    category = classification["category"]
    confidence = classification["confidence_score"]
    reasons = []

    # Check escalation conditions
    if confidence < 0.70:
        reasons.append(f"Low confidence score ({confidence:.2f})")

    if category == "Incident/Outage":
        reasons.append("Incident/Outage always escalated")

    message_lower = raw_message.lower()
    for keyword in ESCALATION_KEYWORDS:
        if keyword in message_lower:
            reasons.append(f'Keyword detected: "{keyword}"')
            break  # one keyword match is enough

    dollar_amounts = _extract_dollar_amounts(raw_message)
    high_amounts = [a for a in dollar_amounts if a > DOLLAR_THRESHOLD]
    if high_amounts:
        reasons.append(
            f"Dollar amount > ${DOLLAR_THRESHOLD:.0f} detected: "
            f"${high_amounts[0]:,.2f}"
        )

    escalated = len(reasons) > 0
    base_queue = ROUTING_TABLE.get(category, "Escalation")

    return {
        "destination_queue": "Escalation" if escalated else base_queue,
        "escalated": escalated,
        "escalation_reason": "; ".join(reasons) if escalated else None,
    }
