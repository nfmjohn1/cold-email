"""Read-only discovery script. Lists every campaign, its sequence, and a sample
of leads. Writes a full dump to discovery_output.json for later inspection.

Usage:
    python discover.py

Requires SMARTLEAD_API_KEY in .env.
"""
from __future__ import annotations

import json
from pathlib import Path

from smartlead_client import SmartLeadClient


def main() -> None:
    client = SmartLeadClient()

    print("Fetching campaigns...\n")
    campaigns = client.list_campaigns()
    if not isinstance(campaigns, list):
        print(f"Unexpected response shape: {type(campaigns).__name__}")
        print(json.dumps(campaigns, indent=2)[:2000])
        return

    print(f"Found {len(campaigns)} campaign(s).\n")
    print("=" * 70)

    full_dump: list[dict] = []

    for c in campaigns:
        cid = c.get("id")
        name = c.get("name", "<no name>")
        status = c.get("status", "?")
        print(f"\n[{cid}] {name}  (status: {status})")
        print("-" * 70)

        # Sequence
        try:
            seq = client.get_sequence(cid)
            steps = seq if isinstance(seq, list) else seq.get("data", seq)
            if isinstance(steps, list):
                print(f"  Sequence: {len(steps)} step(s)")
                for i, step in enumerate(steps, 1):
                    subj = step.get("subject") or step.get("seq_variants", [{}])[0].get("subject", "")
                    delay = step.get("seq_delay_details", {}).get("delay_in_days", "?")
                    print(f"    Step {i}: subject={subj!r}  delay={delay}d")
            else:
                print(f"  Sequence response: {type(steps).__name__}")
        except Exception as e:
            seq = {"error": str(e)}
            print(f"  Sequence fetch failed: {e}")

        # Leads sample
        try:
            leads = client.get_leads(cid, limit=3)
            total = leads.get("total_leads") if isinstance(leads, dict) else None
            print(f"  Leads attached: {total if total is not None else '?'}")
        except Exception as e:
            leads = {"error": str(e)}
            print(f"  Leads fetch failed: {e}")

        full_dump.append({"campaign": c, "sequence": seq, "leads_sample": leads})

    out = Path("discovery_output.json")
    out.write_text(json.dumps(full_dump, indent=2, default=str))
    print(f"\n{'=' * 70}")
    print(f"Full dump written to {out.resolve()}")
    print("Share campaign IDs of the 3 you want copied + I'll build phase 2.")


if __name__ == "__main__":
    main()
