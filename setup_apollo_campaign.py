"""Configure an existing SmartLead campaign with the Apollo cold sequence.

Reads schedule + email accounts + relevant settings from a template campaign
and applies them to the target campaign, then saves the APOLLO_SEQUENCE from
email_sequences.py.

Does NOT touch leads. Use enrich.py to push enriched Apollo leads after this.

Usage:
    python setup_apollo_campaign.py --target-id 123456 --template-id 654321
"""
from __future__ import annotations

import argparse
import os
import sys

from dotenv import load_dotenv

from email_sequences import APOLLO_SEQUENCE
from smartlead_client import SmartLeadClient
from duplicate import build_sequence_payload

load_dotenv()


def default_template_id() -> int | None:
    value = os.getenv("SMARTLEAD_TEMPLATE_CAMPAIGN_ID", "").strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError("SMARTLEAD_TEMPLATE_CAMPAIGN_ID must be an integer") from exc


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target-id", type=int, required=True,
                        help="Campaign ID to configure (must already exist, ideally DRAFTED)")
    parser.add_argument("--template-id", type=int, default=default_template_id(),
                        help="Campaign ID to copy schedule + email accounts from")
    args = parser.parse_args()
    if not args.template_id:
        parser.error("--template-id is required unless SMARTLEAD_TEMPLATE_CAMPAIGN_ID is set")

    client = SmartLeadClient()

    print(f"Reading template campaign {args.template_id}…")
    template = client.get_campaign(args.template_id)
    cron = template.get("scheduler_cron_value") or {}
    print(f"  schedule:                {cron}")
    print(f"  min_time_btwn_emails:    {template.get('min_time_btwn_emails')}")
    print(f"  max_leads_per_day:       {template.get('max_leads_per_day')}")
    print(f"  stop_lead_settings:      {template.get('stop_lead_settings')!r}")

    accounts = client.get_email_accounts(args.template_id)
    account_ids = [a["id"] for a in accounts]
    print(f"  email accounts attached: {len(account_ids)}")

    print(f"\nApplying configuration to target campaign {args.target_id}…")

    print("  applying schedule…")
    client.update_schedule(args.target_id, {
        "timezone": cron.get("tz"),
        "days_of_the_week": cron.get("days"),
        "start_hour": cron.get("startHour"),
        "end_hour": cron.get("endHour"),
        "min_time_btw_emails": template.get("min_time_btwn_emails"),
        "max_new_leads_per_day": template.get("max_leads_per_day"),
        "schedule_start_time": None,
    })

    print("  applying campaign settings…")
    client.update_settings(args.target_id, {
        "stop_lead_settings": template.get("stop_lead_settings") or "REPLY_TO_AN_EMAIL",
        "track_settings": template.get("track_settings") or [],
        "send_as_plain_text": template.get("send_as_plain_text", False),
        "follow_up_percentage": template.get("follow_up_percentage", 100),
        "unsubscribe_text": template.get("unsubscribe_text"),
    })

    print(f"  attaching {len(account_ids)} sender accounts…")
    if account_ids:
        client.assign_email_accounts(args.target_id, account_ids)

    print("  saving Apollo sequence…")
    sequence_payload = build_sequence_payload(APOLLO_SEQUENCE)
    client.save_sequence(args.target_id, sequence_payload)

    print(f"\n✓ Campaign {args.target_id} configured (status remains DRAFTED).")
    print("  Next: run enrich.py to populate leads.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
