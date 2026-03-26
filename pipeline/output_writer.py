"""Appends structured records to output/results.json."""

import json
import os
import logging
import tempfile

logger = logging.getLogger(__name__)

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "output")
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "results.json")


def write_record(record: dict) -> None:
    """Append a record to results.json atomically.

    Creates the file with an empty array if it doesn't exist.
    Loads existing records, appends the new one, and writes back
    via a temp file + rename for atomicity.
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    if os.path.exists(OUTPUT_FILE):
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            try:
                records = json.load(f)
            except json.JSONDecodeError:
                logger.warning("Corrupt results.json — starting fresh")
                records = []
    else:
        records = []

    records.append(record)

    # Write to temp file then rename for atomicity
    fd, tmp_path = tempfile.mkstemp(
        dir=OUTPUT_DIR, suffix=".tmp", prefix="results_"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, OUTPUT_FILE)
        logger.info("Record appended to %s (%d total)", OUTPUT_FILE, len(records))
    except Exception:
        # Clean up temp file on failure
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise
