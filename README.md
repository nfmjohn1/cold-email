# Hire Dimensions Cold Email Agent

Utilities for preparing Apollo lead exports, enriching company context with Perplexity, and configuring or duplicating SmartLead campaigns.

## Public Repo Safety

This repository is intended to publish code only. Keep live credentials, lead exports, generated campaign dumps, logs, enrichment caches, and internal working notes out of git. The `.gitignore` is set up for that boundary.

Before publishing, rotate any keys that have ever lived in a local `.env`, then create a fresh `.env` from `.env.example`.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Fill in:

```bash
SMARTLEAD_API_KEY=
PERPLEXITY_API_KEY=
SENDER_NAME=
SENDER_TITLE=
SENDER_COMPANY=
SENDER_PHONE=
SENDER_WEBSITE_URL=
SENDER_WEBSITE_LABEL=
SENDER_CALENDAR_URL=
SENDER_CALENDAR_LABEL=
```

Optional campaign IDs for the duplication/config scripts:

```bash
SERVICE_NATION_SOURCE_ID=
CARRIER_SOURCE_ID=
CERTAIN_PATH_SOURCE_ID=
SMARTLEAD_TEMPLATE_CAMPAIGN_ID=
```

## Common Commands

Dry-run enrichment:

```bash
python enrich.py --csv path/to/apollo_export.csv --limit 5 --dry-run
```

Upload enriched leads:

```bash
python enrich.py --csv path/to/apollo_export.csv --campaign-id 123456
```

Duplicate configured campaigns:

```bash
python duplicate.py --dry-run
python duplicate.py
```

Configure an Apollo campaign from a template:

```bash
python setup_apollo_campaign.py --target-id 123456 --template-id 654321
```
