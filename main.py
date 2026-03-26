"""ArcVault Triage Agent — watches inbox/ for new .txt files and processes them."""

import os
import sys
import uuid
import shutil
import logging
import time
from datetime import datetime, timezone

from dotenv import load_dotenv
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

from pipeline.classifier import classify, ClassificationError
from pipeline.router import route
from pipeline.output_writer import write_record
from pipeline.webhook_dispatcher import dispatch

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INBOX_DIR = os.path.join(BASE_DIR, "inbox")
PROCESSED_DIR = os.path.join(BASE_DIR, "processed")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("triage-agent")


# ---------------------------------------------------------------------------
# File parsing
# ---------------------------------------------------------------------------
def parse_input_file(filepath: str) -> tuple[str, str]:
    """Read a .txt input file and extract the source channel and message.

    Expected format:
        SOURCE: <channel>
        <blank line or message body>

    Returns (source, message). Defaults source to 'Unknown' if header missing.
    """
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read().strip()

    if not content:
        raise ValueError(f"Empty file: {filepath}")

    lines = content.split("\n", 1)
    first_line = lines[0].strip()

    if first_line.upper().startswith("SOURCE:"):
        source = first_line.split(":", 1)[1].strip()
        message = lines[1].strip() if len(lines) > 1 else ""
    else:
        logger.warning("No SOURCE: header in %s — defaulting to 'Unknown'", filepath)
        source = "Unknown"
        message = content

    if not message:
        raise ValueError(f"No message body in file: {filepath}")

    return source, message


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def process_file(filepath: str) -> None:
    """Run the full triage pipeline on a single input file."""
    filename = os.path.basename(filepath)
    logger.info("=" * 60)
    logger.info("Processing: %s", filename)

    # Step 1: Parse
    source, message = parse_input_file(filepath)
    logger.info("  Source: %s", source)
    logger.info("  Message: %s", message[:80] + ("..." if len(message) > 80 else ""))

    # Step 2: Classify via LLM
    logger.info("  Classifying with LLM...")
    classification = classify(source, message)
    logger.info(
        "  -> Category: %s | Priority: %s | Confidence: %.2f",
        classification["category"],
        classification["priority"],
        classification["confidence_score"],
    )

    # Step 3: Route
    routing = route(classification, message)
    logger.info(
        "  -> Queue: %s | Escalated: %s",
        routing["destination_queue"],
        routing["escalated"],
    )
    if routing["escalation_reason"]:
        logger.info("  -> Escalation reason: %s", routing["escalation_reason"])

    # Step 4: Assemble record
    record = {
        "id": str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "raw_message": message,
        "classification": {
            "category": classification["category"],
            "priority": classification["priority"],
            "confidence_score": classification["confidence_score"],
        },
        "enrichment": {
            "core_issue": classification["core_issue"],
            "identifiers": classification["identifiers"],
            "urgency_signal": classification["urgency_signal"],
        },
        "routing": routing,
        "summary": classification["summary"],
    }

    # Step 5: Write output
    write_record(record)
    logger.info("  Record written to results.json")

    # Step 6: Dispatch webhook
    dispatch(record)

    # Step 7: Move to processed
    dest = os.path.join(PROCESSED_DIR, filename)
    shutil.move(filepath, dest)
    logger.info("  Moved to processed/%s", filename)
    logger.info("  Done.")


# ---------------------------------------------------------------------------
# Watchdog handler
# ---------------------------------------------------------------------------
class InboxHandler(FileSystemEventHandler):
    """Handles new .txt files appearing in the inbox directory."""

    def __init__(self):
        super().__init__()
        self._processed = set()

    def on_created(self, event):
        if event.is_directory:
            return
        if not event.src_path.endswith(".txt"):
            return

        # Deduplicate — Windows may fire multiple events per file
        filepath = os.path.abspath(event.src_path)
        if filepath in self._processed:
            return
        self._processed.add(filepath)

        # Brief delay to let file writes finish
        time.sleep(0.5)

        try:
            process_file(filepath)
        except ClassificationError as e:
            logger.error(
                "Classification failed for %s: %s\nRaw LLM response: %s",
                filepath, e, e.raw_response,
            )
        except Exception as e:
            logger.error("Error processing %s: %s", filepath, e, exc_info=True)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    load_dotenv()
    os.makedirs(INBOX_DIR, exist_ok=True)
    os.makedirs(PROCESSED_DIR, exist_ok=True)

    print("\n" + "=" * 60)
    print("  ArcVault Triage Agent")
    print("=" * 60)
    print(f"  Watching: {INBOX_DIR}")
    print(f"  Output:   {os.path.join(BASE_DIR, 'output', 'results.json')}")
    print(f"  Model:    llama-3.3-70b-versatile (via Groq)")
    print("=" * 60)
    print("  Drop .txt files into inbox/ to begin triage.")
    print("  Press Ctrl+C to stop.\n")

    observer = Observer()
    observer.schedule(InboxHandler(), INBOX_DIR, recursive=False)
    observer.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        observer.stop()
    observer.join()


if __name__ == "__main__":
    main()
