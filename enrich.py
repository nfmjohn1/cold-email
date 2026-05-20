"""Apollo → enriched → SmartLead pipeline.

For each lead in an Apollo CSV: queries Perplexity for verifiable facts about
the company, generates a 1-sentence personalized opener, then pushes the lead
to a target SmartLead campaign with custom_fields populated.

Custom fields written to each lead:
  personalized_opener   1-sentence opener for email 1 (always set)
  is_actively_hiring    "true" / "false" / "" — intent signal
  review_summary        e.g. "4.8★ on Google (312 reviews)" or empty
  years_in_business     number or empty
  services              "residential" / "commercial" / "both" / empty
  verified_fact         one factual sentence we anchored the opener on

Usage:
  # dry-run on first 5 leads, no SmartLead writes — review enrichment quality
  python enrich.py --csv apollo_export.csv --campaign-id 3283190 --limit 5 --dry-run

  # full run
  python enrich.py --csv apollo_export.csv --campaign-id 3283190

Caches results by email in enrich_cache.json so re-runs skip already-enriched
leads (saves Perplexity cost on retries / partial failures).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import traceback
from pathlib import Path

from perplexity_client import PerplexityClient
from smartlead_client import SmartLeadClient


# ---------- Apollo CSV parsing ----------

# Apollo exports can vary in casing / spacing. Try these in order per field.
COLUMN_ALIASES = {
    "first_name":     ["First Name", "first_name", "First name"],
    "last_name":      ["Last Name", "last_name", "Last name"],
    "email":          ["Email", "Email Address", "Work Email", "email"],
    "phone_number":   ["Mobile Phone", "Work Direct Phone", "Corporate Phone", "Phone", "phone"],
    "company_name":   ["Company Name", "Company", "company", "Account Name"],
    "website":        ["Website", "Company Website", "website"],
    # Prefer company location over personal — we enrich about the SHOP not the person.
    "city":           ["Company City", "Headquarters City", "City", "Person City"],
    "state":          ["Company State", "Headquarters State", "State", "Person State"],
    "country":        ["Company Country", "Headquarters Country", "Country", "Person Country"],
    # Apollo uses "Person Linkedin Url" (lowercase i, "Url" not "URL").
    "linkedin":       ["Person Linkedin Url", "Person LinkedIn URL", "LinkedIn URL", "linkedin_profile"],
    "title":          ["Title", "Job Title", "title"],
    "industry":       ["Industry", "industry"],
    "employees":      ["# Employees", "Employees", "Headcount"],
}


def col(row: dict, field: str) -> str:
    for alias in COLUMN_ALIASES.get(field, []):
        if alias in row and row[alias]:
            value = row[alias].strip()
            # Apollo prefixes phone exports with ' to force Excel text formatting
            if field == "phone_number" and value.startswith("'"):
                value = value[1:].strip()
            return value
    return ""


def read_apollo_csv(path: str) -> list[dict]:
    leads = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            email = col(row, "email")
            if not email:
                continue
            leads.append({
                "first_name":   col(row, "first_name"),
                "last_name":    col(row, "last_name"),
                "email":        email,
                "phone_number": col(row, "phone_number"),
                "company_name": col(row, "company_name"),
                "website":      col(row, "website"),
                "city":         col(row, "city"),
                "state":        col(row, "state"),
                "country":      col(row, "country"),
                "linkedin":     col(row, "linkedin"),
                "title":        col(row, "title"),
            })
    return leads


# ---------- Perplexity enrichment ----------

ENRICHMENT_PROMPT = """You are researching an HVAC contractor for a B2B cold email. Be conservative — if a field can't be verified from public web sources, return null. Do NOT make up facts.

Company: {company}
Location: {city}, {state}
Website (if known): {website}

Research the company on the live web. Return ONLY a JSON object — no preamble, no markdown fences:

{{
  "is_actively_hiring": <true if you find a current job posting for HVAC service tech, installer, or similar role on their site, Indeed, ZipRecruiter, or LinkedIn; false if you specifically see they are not hiring; null if unknown>,
  "review_rating": <number 0.0-5.0 from Google Business or null>,
  "review_count": <integer or null>,
  "years_in_business": <integer or null — only if explicitly stated on website, BBB, or About page>,
  "services": <"residential" or "commercial" or "both" or null>,
  "verified_fact": <one factual sentence you can support with a source. Examples: "they offer 24/7 emergency service", "Carrier dealer", "founded in 1985", "rated 4.8 stars with 312 Google reviews". null if nothing specific is verifiable>,
  "personalized_opener": <one sentence cold email opener, max 25 words. See rules below>
}}

Rules for personalized_opener:
- NEVER use em dashes (—). Use periods between sentences. This is critical. Two short sentences are better than one with an em dash.
- The opener should sound like a contractor talking to another contractor. Not corporate speak.
- BANNED phrases (do not use): "solid differentiator", "kind of dedication we respect", "solid staying power", "in a competitive market", "running a tight ship", "the kind of shop our software is built for", "that's impressive". These are tells of generic AI writing.
- VARY your sentence structure across leads. Sometimes the fact alone is enough. Sometimes ask a follow-on question. Sometimes use two short sentences.
- Good opener examples (varied structures, plain talk, NO em dashes):
  * "Saw {{company}} has been around 25 years. Must be doing something right."
  * "Noticed you're a Carrier dealer in Phoenix. Quick question."
  * "{{company}} doing 24/7 service across Dallas. Bet hiring is a constant grind."
  * "5.0★ on Google with 300+ reviews. Congrats."
  * "Saw the BBB A+ rating going back to 2019. Real one."
- If verified_fact IS null, output exactly this safe generic line: "Hope your season's been busy. Quick question for you."
- Lead with "Saw," "Noticed," or just open with the fact directly.
- Maximum 22 words. Shorter is better.
- Sound like Paul, a contractor's friend. Not a SaaS marketer.
- Never claim a fact you can't verify.

Output ONLY the JSON object."""

GENERIC_OPENER = "Hope your season's been busy. Quick question for you."


def enrich_lead(client: PerplexityClient, lead: dict) -> dict:
    """Returns a dict of the JSON fields. On any failure, returns generic fallback."""
    prompt = ENRICHMENT_PROMPT.format(
        company=lead["company_name"] or "(unknown)",
        city=lead["city"] or "(unknown)",
        state=lead["state"] or "",
        website=lead["website"] or "(unknown)",
    )
    try:
        result = client.chat_json(prompt)
    except Exception as e:
        print(f"    perplexity failed for {lead['email']}: {e}", file=sys.stderr)
        return {
            "is_actively_hiring": None,
            "review_rating": None,
            "review_count": None,
            "years_in_business": None,
            "services": None,
            "verified_fact": None,
            "personalized_opener": GENERIC_OPENER,
        }
    # Normalize: ensure personalized_opener is always set
    if not result.get("personalized_opener"):
        result["personalized_opener"] = GENERIC_OPENER
    return result


# ---------- SmartLead payload shaping ----------

def build_review_summary(rating: float | None, count: int | None) -> str:
    if rating is None and count is None:
        return ""
    if rating is None:
        return f"{count}+ reviews on Google"
    if count is None:
        return f"{rating:.1f}★ on Google"
    return f"{rating:.1f}★ on Google ({count}+ reviews)"


def to_smartlead_lead(lead: dict, facts: dict) -> dict:
    location = ", ".join(p for p in [lead["city"], lead["state"]] if p)
    payload: dict = {
        "first_name":      lead["first_name"],
        "last_name":       lead["last_name"],
        "email":           lead["email"],
        "company_name":    lead["company_name"],
        "website":         lead["website"],
        "location":        location,
        "linkedin_profile": lead["linkedin"],
        "custom_fields": {
            "personalized_opener": facts.get("personalized_opener") or GENERIC_OPENER,
            "is_actively_hiring":  "" if facts.get("is_actively_hiring") is None
                                       else str(facts["is_actively_hiring"]).lower(),
            "review_summary":      build_review_summary(facts.get("review_rating"), facts.get("review_count")),
            "years_in_business":   "" if facts.get("years_in_business") is None
                                       else str(facts["years_in_business"]),
            "services":            facts.get("services") or "",
            "verified_fact":       facts.get("verified_fact") or "",
        },
    }
    if lead["phone_number"]:
        payload["phone_number"] = lead["phone_number"]
    return {k: v for k, v in payload.items() if v not in ("", None) or k == "custom_fields"}


# ---------- caching ----------

# Cache keys on normalized company name so multiple contacts at the same shop
# share one Perplexity call. Falls back to email when company is missing.
CACHE_PATH = Path("enrich_cache.json")


def cache_key(lead: dict) -> str:
    company = (lead.get("company_name") or "").strip().lower()
    if company:
        # collapse internal whitespace + strip trailing legal suffixes for better matching
        company = " ".join(company.split())
        for suffix in (" inc.", " inc", " llc", " l.l.c.", " co.", " co", " corp.", " corp", " ltd.", " ltd"):
            if company.endswith(suffix):
                company = company[: -len(suffix)].strip()
                break
        return f"company:{company}"
    return f"email:{lead.get('email', '').lower()}"


def load_cache() -> dict[str, dict]:
    if CACHE_PATH.exists():
        return json.loads(CACHE_PATH.read_text())
    return {}


def save_cache(cache: dict) -> None:
    CACHE_PATH.write_text(json.dumps(cache, indent=2))


# ---------- main ----------

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True, help="Apollo CSV export path")
    parser.add_argument("--campaign-id", type=int,
                        help="SmartLead campaign id to push enriched leads into. Required unless --dry-run.")
    parser.add_argument("--limit", type=int, default=None,
                        help="only process the first N leads (for testing)")
    parser.add_argument("--dry-run", action="store_true",
                        help="enrich + print samples, don't push to SmartLead")
    parser.add_argument("--no-cache", action="store_true",
                        help="ignore enrich_cache.json (re-query Perplexity for everyone)")
    args = parser.parse_args()

    if not args.dry_run and not args.campaign_id:
        parser.error("--campaign-id is required unless --dry-run")

    leads = read_apollo_csv(args.csv)
    if args.limit:
        leads = leads[: args.limit]
    print(f"Read {len(leads)} lead(s) from {args.csv}\n")

    pp = PerplexityClient()
    cache = {} if args.no_cache else load_cache()
    enriched_payloads = []
    fact_summary = {"with_fact": 0, "generic": 0, "hiring": 0}

    for i, lead in enumerate(leads, 1):
        key = cache_key(lead)
        if key in cache:
            facts = cache[key]
            note = "cached (shared with another contact at this company)"
        else:
            print(f"[{i}/{len(leads)}] enriching {lead['company_name']!r} ({lead['email']})…")
            facts = enrich_lead(pp, lead)
            cache[key] = facts
            save_cache(cache)
            note = facts.get("verified_fact") or "no specific fact"
        enriched_payloads.append(to_smartlead_lead(lead, facts))
        if facts.get("verified_fact"):
            fact_summary["with_fact"] += 1
        else:
            fact_summary["generic"] += 1
        if facts.get("is_actively_hiring") is True:
            fact_summary["hiring"] += 1
        print(f"  → {note}")
        print(f"    opener: {facts.get('personalized_opener')!r}")

    print(f"\n{'=' * 70}")
    print(f"  Enrichment summary: {fact_summary['with_fact']} with verified fact, "
          f"{fact_summary['generic']} generic, {fact_summary['hiring']} actively hiring")
    print("=" * 70)

    if args.dry_run:
        print("\n[dry-run] sample of first 3 SmartLead payloads:")
        print(json.dumps(enriched_payloads[:3], indent=2))
        return 0

    sl = SmartLeadClient()
    print(f"\nUploading {len(enriched_payloads)} leads to campaign {args.campaign_id} "
          f"(batches of 100)…")
    for i in range(0, len(enriched_payloads), 100):
        batch = enriched_payloads[i : i + 100]
        sl.add_leads(args.campaign_id, batch)
        print(f"  sent {min(i + 100, len(enriched_payloads))}/{len(enriched_payloads)}")
    print("\n✓ done.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)
    except Exception:
        traceback.print_exc()
        sys.exit(1)
