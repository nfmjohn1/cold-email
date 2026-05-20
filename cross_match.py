"""Find Apollo campaign leads that already exist in any other SmartLead
campaign. Output: console summary + cross_match_duplicates.json with full
detail of each duplicate and which other campaign(s) it lives in.

Usage:
    python cross_match.py --apollo-id 123456
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from smartlead_client import SmartLeadClient


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apollo-id", type=int, required=True,
                        help="Campaign ID to cross-match (the new Apollo one)")
    args = parser.parse_args()

    client = SmartLeadClient()

    print("Listing campaigns…")
    campaigns = client.list_campaigns()
    others = [c for c in campaigns if c.get("id") != args.apollo_id]
    print(f"Cross-matching against {len(others)} other campaigns.\n")

    # email (lowercased) -> [ {campaign_id, campaign_name, status, lead_status, lead_category_id} ]
    email_to_other_campaigns: dict[str, list[dict]] = defaultdict(list)

    for c in others:
        cid = c["id"]
        cname = c.get("name", "?")
        cstatus = c.get("status", "?")
        count = 0
        try:
            for row in client.iter_leads(cid):
                email = ((row.get("lead") or {}).get("email") or "").strip().lower()
                if not email:
                    continue
                email_to_other_campaigns[email].append({
                    "campaign_id": cid,
                    "campaign_name": cname,
                    "campaign_status": cstatus,
                    "lead_status": row.get("status"),
                    "lead_category_id": row.get("lead_category_id"),
                })
                count += 1
        except Exception as e:  # noqa: BLE001
            print(f"  ✗ skipped {cname[:55]} ({cstatus}): {e}")
            continue
        print(f"  pulled {count:>5} leads  {cname[:55]:<55}  status={cstatus}")

    total_other = sum(len(v) for v in email_to_other_campaigns.values())
    print(f"\nTotal lead-in-campaign rows pulled: {total_other:,}")
    print(f"Distinct emails in other campaigns:  {len(email_to_other_campaigns):,}")

    # Walk Apollo leads
    print(f"\nWalking Apollo campaign {args.apollo_id}…")
    duplicates = []
    apollo_count = 0
    for row in client.iter_leads(args.apollo_id):
        apollo_count += 1
        lead = row.get("lead") or {}
        email = (lead.get("email") or "").strip().lower()
        if email and email in email_to_other_campaigns:
            duplicates.append({
                "campaign_lead_map_id": row.get("campaign_lead_map_id"),
                "email": email,
                "first_name": lead.get("first_name"),
                "last_name": lead.get("last_name"),
                "company_name": lead.get("company_name"),
                "in_other_campaigns": email_to_other_campaigns[email],
            })

    print(f"\n{'=' * 70}")
    print(f"  Apollo leads scanned:  {apollo_count:,}")
    print(f"  Duplicates found:      {len(duplicates):,}  ({len(duplicates) * 100 / max(apollo_count,1):.1f}%)")
    print(f"{'=' * 70}\n")

    if duplicates:
        # Breakdown by other-campaign
        per_campaign = defaultdict(int)
        per_status = defaultdict(int)
        for d in duplicates:
            for oc in d["in_other_campaigns"]:
                per_campaign[(oc["campaign_id"], oc["campaign_name"], oc["campaign_status"])] += 1
                per_status[oc["campaign_status"]] += 1

        print("Apollo leads also present in these campaigns:")
        for (cid, cname, cstatus), n in sorted(per_campaign.items(), key=lambda x: -x[1]):
            print(f"  {n:>4}  [{cstatus:<10}]  {cname[:60]}  (id {cid})")

        print(f"\nBy status of the OTHER campaign:")
        for s, n in sorted(per_status.items(), key=lambda x: -x[1]):
            print(f"  {n:>4}  {s}")

    out = Path("cross_match_duplicates.json")
    out.write_text(json.dumps(duplicates, indent=2, default=str))
    print(f"\nFull list written to {out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
