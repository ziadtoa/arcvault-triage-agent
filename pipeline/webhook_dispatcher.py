"""Dispatches classified records to webhook.site endpoints."""

import os
import logging

import requests

logger = logging.getLogger(__name__)

QUEUE_ENV_MAP = {
    "Engineering": "WEBHOOK_ENGINEERING",
    "Billing": "WEBHOOK_BILLING",
    "Product": "WEBHOOK_PRODUCT",
    "IT_Security": "WEBHOOK_IT_SECURITY",
    "Escalation": "WEBHOOK_ESCALATION",
}

TIMEOUT = 5  # seconds


def dispatch(record: dict) -> None:
    """POST the full record to the webhook URL for its destination queue.

    Skips gracefully if the URL is not configured. Logs success or failure
    without crashing.
    """
    queue = record.get("routing", {}).get("destination_queue", "")
    env_var = QUEUE_ENV_MAP.get(queue)

    if not env_var:
        logger.warning("No webhook mapping for queue: %s", queue)
        return

    url = os.environ.get(env_var, "").strip()
    if not url:
        logger.warning(
            "Webhook URL not configured for %s (env: %s) — skipping dispatch",
            queue, env_var,
        )
        return

    try:
        resp = requests.post(url, json=record, timeout=TIMEOUT)
        logger.info(
            "Webhook dispatched to %s [%s] — status %d",
            queue, url, resp.status_code,
        )
    except requests.RequestException as e:
        logger.error("Webhook dispatch failed for %s: %s", queue, e)
