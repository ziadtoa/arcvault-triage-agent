# ArcVault Triage Agent

An AI-powered support ticket intake and triage pipeline for ArcVault,
a fictional B2B SaaS company. The agent classifies incoming customer
messages, extracts structured entities, routes them to the correct team
queue, and dispatches webhook notifications — triggered automatically
by dropping `.txt` files into a watched folder.

Built as a submission for the Valsoft AI Engineer technical assessment.

---

## How It Works

```
inbox/message.txt → LLM (Groq) → Router → results.json
                                        └→ webhook.site
                                        └→ processed/
```

1. Drop a `.txt` file into `inbox/`
2. The agent classifies it (category, priority, confidence score)
3. Extracts key entities (identifiers, core issue, urgency signal)
4. Routes to the correct queue using pure-Python logic
5. Flags for human escalation if confidence < 70% or escalation
   criteria match
6. Appends a structured JSON record to `output/results.json`
7. POSTs the full record to the configured webhook endpoint
8. Moves the file to `processed/`

---

## Project Structure

```
arcvault-triage/
├── main.py                   # Entry point — runs the watchdog loop
├── pipeline/
│   ├── llm_client.py         # Groq API wrapper with retry logic
│   ├── prompts.py            # All prompt templates (single source of truth)
│   ├── classifier.py         # LLM call → validated structured dict
│   ├── router.py             # Routing table + escalation — pure Python, no LLM
│   ├── output_writer.py      # Atomic append to results.json
│   └── webhook_dispatcher.py # POSTs record to webhook.site per queue
├── tests/                    # 5 sample input files
├── inbox/                    # Drop files here to trigger processing
├── processed/                # Files moved here after processing
└── output/
    └── results.json          # All processed records
```

---

## Prerequisites

- Python 3.10 or higher
- A free Groq API key — sign up at [console.groq.com](https://console.groq.com)
  (no credit card required)
- *(Optional)* Five webhook.site URLs for queue simulation — open
  [webhook.site](https://webhook.site) in five tabs, each tab gives
  you a unique URL

---

## Setup

**1. Install dependencies**
```bash
pip install -r requirements.txt
```

**2. Configure environment variables**

Windows:
```bash
copy .env.example .env
```
macOS / Linux:
```bash
cp .env.example .env
```

Open `.env` and fill in your values:
```env
GROQ_API_KEY=gsk_your_key_here

# Optional — agent skips dispatch gracefully if not set
WEBHOOK_ENGINEERING=https://webhook.site/your-uuid-1
WEBHOOK_BILLING=https://webhook.site/your-uuid-2
WEBHOOK_PRODUCT=https://webhook.site/your-uuid-3
WEBHOOK_IT_SECURITY=https://webhook.site/your-uuid-4
WEBHOOK_ESCALATION=https://webhook.site/your-uuid-5
```

**3. Start the agent**
```bash
python main.py
```

You should see:
```
============================================================
  ArcVault Triage Agent
============================================================
  Watching: ...\arcvault-triage\inbox
  Output:   ...\arcvault-triage\output\results.json
  Model:    llama-3.3-70b-versatile (via Groq)
============================================================
  Drop .txt files into inbox/ to begin triage.
  Press Ctrl+C to stop.
```

---

## Testing

Each sample file in `tests/` contains a `SOURCE:` header followed by
the raw message body.

Windows:
```bash
copy tests\sample_01_email_403.txt inbox\
```
macOS / Linux:
```bash
cp tests/sample_01_email_403.txt inbox/
```

Run all five samples to see all queue types and both escalation rules:

| Sample | Source | Expected Category | Expected Queue |
|--------|--------|-------------------|----------------|
| sample_01_email_403.txt | Email | Bug Report | Engineering |
| sample_02_webform_bulk_export.txt | Web Form | Feature Request | Product |
| sample_03_portal_invoice.txt | Support Portal | Billing Issue | **Escalation** (>$500) |
| sample_04_email_sso.txt | Email | Technical Question | IT_Security |
| sample_05_webform_dashboard_down.txt | Web Form | Incident/Outage | **Escalation** (outage) |

---

## Sample Output

Each processed message produces a record like this:
```json
{
  "id": "67b0bc72-e8c2-4adf-8f7e-f0a76b84c64a",
  "timestamp": "2026-03-26T18:33:21Z",
  "source": "Email",
  "raw_message": "Hi, I tried logging in this morning and keep getting
                   a 403 error...",
  "classification": {
    "category": "Bug Report",
    "priority": "Medium",
    "confidence_score": 0.9
  },
  "enrichment": {
    "core_issue": "User cannot log in due to a 403 error after a recent update.",
    "identifiers": ["arcvault.io/user/jsmith"],
    "urgency_signal": "Medium"
  },
  "routing": {
    "destination_queue": "Engineering",
    "escalated": false,
    "escalation_reason": null
  },
  "summary": "Customer jsmith is receiving a 403 error since last
               Tuesday's update. Account access is fully blocked.
               Routed to Engineering for investigation."
}
```

Full output for all five samples is in `output/results.json`.

---

## Architecture Decisions

**Single LLM call for classification + enrichment + summarization**
All three steps run in one Groq API call. This reduces latency
(one round-trip vs three), reduces cost (system prompt sent once),
and improves coherence (the summary references enriched identifiers
produced in the same reasoning pass).

**Routing and escalation are pure Python — zero LLM**
Routing is a deterministic lookup table. Escalation is an explicit
set of business rules. Using an LLM for either would add cost,
latency, and nondeterminism where none is needed. Python `if`
statements are instant, free, and auditable.

**Escalation rules**
A ticket is escalated (overriding the normal queue) if any of:
- Confidence score < 0.70
- Category is Incident/Outage (always escalated)
- Message contains: `outage`, `down for all users`, `all users affected`,
  `multiple users affected`
- A dollar amount exceeding $500 is detected in the message

**Watched folder trigger**
Chosen over HTTP webhooks or email polling because it requires zero
infrastructure, is visually demonstrable, and watchdog uses OS-native
file notification APIs (no polling overhead).

---

## Documentation

Full architecture write-up, prompt documentation, and output record
analysis: [`ArcVault_Triage_Agent_Documentation.pdf`](./ArcVault_Triage_Agent_Documentation.pdf)
