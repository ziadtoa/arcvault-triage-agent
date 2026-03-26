"""Groq API wrapper with retry logic."""

import os
import time
import logging

from groq import Groq, APIStatusError, APIConnectionError

logger = logging.getLogger(__name__)

MODEL = "llama-3.3-70b-versatile"
MAX_RETRIES = 3
BASE_DELAY = 1.0  # seconds


class LLMError(Exception):
    """Raised when the LLM call fails after all retries."""


def call_llm(prompt: str, system: str) -> str:
    """Send a prompt to Groq and return the raw text response.

    Retries up to 3 times with exponential backoff on rate-limit
    or connection errors.
    """
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise LLMError("GROQ_API_KEY is not set in environment")

    client = Groq(api_key=api_key)
    last_error = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=1024,
            )
            return response.choices[0].message.content

        except APIStatusError as e:
            last_error = e
            if e.status_code == 429:
                delay = BASE_DELAY * (2 ** (attempt - 1))
                logger.warning(
                    "Rate limited (attempt %d/%d). Retrying in %.1fs...",
                    attempt, MAX_RETRIES, delay,
                )
                time.sleep(delay)
            else:
                raise LLMError(
                    f"Groq API error (status {e.status_code}): {e.message}"
                ) from e

        except APIConnectionError as e:
            last_error = e
            delay = BASE_DELAY * (2 ** (attempt - 1))
            logger.warning(
                "Connection error (attempt %d/%d). Retrying in %.1fs...",
                attempt, MAX_RETRIES, delay,
            )
            time.sleep(delay)

    raise LLMError(
        f"LLM call failed after {MAX_RETRIES} attempts: {last_error}"
    ) from last_error
