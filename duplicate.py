"""Duplicate the 3 source campaigns into new JAM campaigns.

For each source campaign:
  1. Create new campaign (status: DRAFTED)
  2. Copy schedule (timezone, business hours/days, send-rate)
  3. Copy stop-on-reply + max-leads-per-day + min-time-between-emails settings
  4. Assign the same sender email accounts as source
  5. Walk source's leads, filter out anyone who already replied (lead_category_id
     set) or unsubscribed, and add the rest to the new campaign
  6. Write the new 3-email JAM sequence

Nothing auto-sends — new campaigns stay in DRAFTED status until you flip them on
in the SmartLead UI.

Usage:
    python duplicate.py            # actually creates the campaigns
    python duplicate.py --dry-run  # preview what would happen, no writes
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from email_sequences import SEQUENCES
from smartlead_client import SmartLeadClient

# Only re-target leads who fully completed the prior sequence without bouncing,
# blocking, replying, or unsubscribing. Anything else is a skip. (SmartLead's
# stop_lead_settings=REPLY_TO_AN_EMAIL on the source campaigns already moves
# repliers out of COMPLETED, so this catches replies that happened during the
# sequence. Replies that arrive after a campaign completes are an edge case;
# they remain COMPLETED — see summary report for those leads.)
ALLOWED_STATUS = "COMPLETED"

# Lead fields to copy (drop SmartLead internal fields).
LEAD_FIELDS = (
    "first_name",
    "last_name",
    "email",
    "phone_number",
    "company_name",
    "website",
    "location",
    "linkedin_profile",
    "company_url",
    "custom_fields",
)


def should_skip_lead(row: dict) -> tuple[bool, str | None]:
    """Returns (skip, reason). Excludes anyone who didn't cleanly complete the
    prior sequence — bounces, replies, unsubs, in-progress, blocked, etc."""
    status = (row.get("status") or "").upper()
    if status != ALLOWED_STATUS:
        return True, f"status={status or 'NULL'}"
    if row.get("lead_category_id") is not None:
        return True, f"categorized (id={row['lead_category_id']})"
    lead = row.get("lead") or {}
    if lead.get("is_unsubscribed"):
        return True, "unsubscribed"
    if not lead.get("email"):
        return True, "no email"
    return False, None


def shape_lead(row: dict) -> dict:
    lead = row.get("lead") or {}
    return {k: lead.get(k) for k in LEAD_FIELDS if lead.get(k) is not None}


def build_sequence_payload(emails: list[dict]) -> list[dict]:
    """Convert the email_sequences.SEQUENCES['emails'] structure into SmartLead's
    POST /sequences payload format."""
    payload = []
    for email in emails:
        step = {
            "seq_number": email["step"],
            "seq_delay_details": {"delay_in_days": email["delay_days"]},
        }
        variants = email["variants"]
        if len(variants) == 1:
            v = variants[0]
            step["subject"] = v["subject"]
            step["email_body"] = v["body"]
        else:
            split = round(100 / len(variants))
            step["variant_distribution_type"] = "MANUAL_EQUAL"
            step["seq_variants"] = [
                {
                    "variant_label": v["label"],
                    "subject": v["subject"],
                    "email_body": v["body"],
                    "variant_distribution_percentage": split,
                }
                for v in variants
            ]
        payload.append(step)
    return payload


def duplicate_one(client: SmartLeadClient, spec: dict, dry_run: bool) -> dict:
    src_id = spec["source_id"]
    new_name = spec["new_name"]
    audience = spec["audience"]
    if not src_id:
        raise RuntimeError(
            f"source campaign id missing for {audience}. "
            "Set the matching *_SOURCE_ID value in .env."
        )

    print(f"\n{'=' * 72}")
    print(f"  {audience}  (source campaign {src_id} → new: {new_name!r})")
    print("=" * 72)

    # --- read source ---
    print("  reading source campaign settings…")
    src = client.get_campaign(src_id)
    cron = src.get("scheduler_cron_value") or {}
    print(f"    schedule: {cron}")
    print(f"    min_time_btwn_emails: {src.get('min_time_btwn_emails')}")
    print(f"    max_leads_per_day:    {src.get('max_leads_per_day')}")
    print(f"    stop_lead_settings:   {src.get('stop_lead_settings')!r}")

    print("  reading source email accounts…")
    accounts = client.get_email_accounts(src_id)
    account_ids = [a["id"] for a in accounts]
    print(f"    {len(account_ids)} sender account(s) attached")

    print("  reading + filtering source leads…")
    keep: list[dict] = []
    skip_reasons: dict[str, int] = {}
    for row in client.iter_leads(src_id):
        skip, reason = should_skip_lead(row)
        if skip:
            skip_reasons[reason or "unknown"] = skip_reasons.get(reason or "unknown", 0) + 1
            continue
        keep.append(shape_lead(row))
    print(f"    keeping {len(keep)} lead(s)")
    if skip_reasons:
        print(f"    skipping {sum(skip_reasons.values())} lead(s):")
        for reason, n in sorted(skip_reasons.items(), key=lambda kv: -kv[1]):
            print(f"      - {reason}: {n}")

    sequence_payload = build_sequence_payload(spec["emails"])

    if dry_run:
        print("  [dry-run] would create campaign and write:")
        print(f"    {len(sequence_payload)} email steps")
        print(f"    {len(account_ids)} sender accounts")
        print(f"    {len(keep)} leads")
        return {
            "source_id": src_id,
            "new_name": new_name,
            "would_keep": len(keep),
            "would_skip": sum(skip_reasons.values()),
            "skip_breakdown": skip_reasons,
        }

    # --- write new campaign ---
    print("  creating new campaign…")
    created = client.create_campaign(name=new_name, client_id=src.get("client_id"))
    new_id = created.get("id") or (created.get("data") or {}).get("id")
    if not new_id:
        raise RuntimeError(f"could not parse new campaign id from {created!r}")
    print(f"    created id={new_id}")

    print("  applying schedule…")
    sched_payload = {
        "timezone": cron.get("tz"),
        "days_of_the_week": cron.get("days"),
        "start_hour": cron.get("startHour"),
        "end_hour": cron.get("endHour"),
        "min_time_btw_emails": src.get("min_time_btwn_emails"),
        "max_new_leads_per_day": src.get("max_leads_per_day"),
        "schedule_start_time": None,
    }
    client.update_schedule(new_id, sched_payload)

    print("  applying campaign settings…")
    client.update_settings(new_id, {
        "stop_lead_settings": src.get("stop_lead_settings") or "REPLY_TO_AN_EMAIL",
        "track_settings": src.get("track_settings") or [],
        "send_as_plain_text": src.get("send_as_plain_text", False),
        "follow_up_percentage": src.get("follow_up_percentage", 100),
        "unsubscribe_text": src.get("unsubscribe_text"),
    })

    print(f"  attaching {len(account_ids)} sender accounts…")
    if account_ids:
        client.assign_email_accounts(new_id, account_ids)

    print("  writing JAM sequence…")
    client.save_sequence(new_id, sequence_payload)

    if keep:
        print(f"  uploading {len(keep)} leads (batches of 100)…")
        for i in range(0, len(keep), 100):
            batch = keep[i : i + 100]
            client.add_leads(new_id, batch)
            print(f"    sent {min(i + 100, len(keep))}/{len(keep)}")

    print(f"  ✓ done. New campaign id = {new_id} (status: DRAFTED)")
    return {
        "source_id": src_id,
        "new_id": new_id,
        "new_name": new_name,
        "leads_added": len(keep),
        "leads_skipped": sum(skip_reasons.values()),
        "skip_breakdown": skip_reasons,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="don't write anything")
    parser.add_argument(
        "--only", help="run for one audience key only (service_nation|carrier|certain_path)"
    )
    args = parser.parse_args()

    client = SmartLeadClient()
    summary = []
    for key, spec in SEQUENCES.items():
        if args.only and args.only != key:
            continue
        try:
            summary.append(duplicate_one(client, spec, dry_run=args.dry_run))
        except Exception as e:  # noqa: BLE001
            print(f"\n  ✗ FAILED for {key}: {e}", file=sys.stderr)
            summary.append({"source_id": spec["source_id"], "error": str(e)})

    print(f"\n{'=' * 72}")
    print("  SUMMARY")
    print("=" * 72)
    print(json.dumps(summary, indent=2, default=str))

    out = Path("duplicate_summary.json")
    out.write_text(json.dumps(summary, indent=2, default=str))
    print(f"\nWritten to {out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
