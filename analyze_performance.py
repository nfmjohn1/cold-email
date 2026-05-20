"""Pulls per-step engagement for every past campaign and ranks subject lines by
open rate, click rate, and reply count. Output goes to performance_report.json
+ a stdout table so we can see what actually performed in the wild."""
from __future__ import annotations

import json
import os
import requests
from collections import defaultdict
from dotenv import load_dotenv

load_dotenv()
KEY = os.getenv("SMARTLEAD_API_KEY")
BASE = "https://server.smartlead.ai/api/v1"


def get(path: str, params: dict | None = None) -> dict | list:
    p = {**(params or {}), "api_key": KEY}
    r = requests.get(f"{BASE}{path}", params=p, timeout=30)
    r.raise_for_status()
    return r.json()


def main() -> None:
    campaigns = get("/campaigns/")
    print(f"Pulling step-level analytics for {len(campaigns)} campaigns…\n")

    rows = []
    for c in campaigns:
        cid = c["id"]
        try:
            seq = get(f"/campaigns/{cid}/sequences")
            analytics = get(
                f"/campaigns/{cid}/sequence-analytics",
                params={"start_date": "2025-12-01", "end_date": "2026-12-31"},
            )
        except requests.HTTPError as e:
            print(f"  skip {cid}: {e}")
            continue
        if not seq or not analytics.get("data"):
            continue
        # zip sequence steps with their analytics by seq id
        ana_by_id = {a["email_campaign_seq_id"]: a for a in analytics["data"]}
        for step in seq:
            sid = step.get("id")
            stats = ana_by_id.get(sid)
            if not stats:
                continue
            sent = stats.get("sent_count") or 0
            if sent == 0:
                continue
            # Pull the step's subject — fallback to first variant if step has variants
            subject = step.get("subject") or ""
            if not subject and step.get("sequence_variants"):
                subject = step["sequence_variants"][0].get("subject", "")
            rows.append({
                "campaign_id": cid,
                "campaign_name": c.get("name", ""),
                "campaign_status": c.get("status"),
                "step": step.get("seq_number"),
                "subject": subject,
                "sent": sent,
                "open_count": stats.get("open_count") or 0,
                "click_count": stats.get("click_count") or 0,
                "reply_count": stats.get("reply_count") or 0,
                "bounce_count": stats.get("bounce_count") or 0,
                "unsub_count": stats.get("unsubscribed_count") or 0,
                "open_rate": (stats.get("open_count") or 0) / sent if sent else 0,
                "click_rate": (stats.get("click_count") or 0) / sent if sent else 0,
                "reply_rate": (stats.get("reply_count") or 0) / sent if sent else 0,
            })

    # Save full dump
    with open("performance_report.json", "w") as f:
        json.dump(rows, f, indent=2, default=str)
    print(f"\nSaved {len(rows)} step-level records to performance_report.json\n")

    # Filter to rows with subjects + meaningful sample size
    qualified = [r for r in rows if r["subject"] and r["sent"] >= 50]

    # Top subjects by open rate
    print(f"\n{'=' * 90}")
    print("  TOP 10 SUBJECTS BY OPEN RATE  (≥50 sent)")
    print("=" * 90)
    qualified.sort(key=lambda r: -r["open_rate"])
    print(f"  {'Open%':>6}  {'Click%':>6}  {'Sent':>5}  {'Reply':>5}  Subject")
    for r in qualified[:10]:
        print(f"  {r['open_rate']*100:5.1f}%  {r['click_rate']*100:5.1f}%  {r['sent']:>5}  {r['reply_count']:>5}  {r['subject'][:65]}")

    # Top subjects by click rate
    print(f"\n{'=' * 90}")
    print("  TOP 10 SUBJECTS BY CLICK RATE  (≥50 sent)")
    print("=" * 90)
    qualified.sort(key=lambda r: -r["click_rate"])
    print(f"  {'Click%':>6}  {'Open%':>6}  {'Sent':>5}  {'Reply':>5}  Subject")
    for r in qualified[:10]:
        print(f"  {r['click_rate']*100:5.1f}%  {r['open_rate']*100:5.1f}%  {r['sent']:>5}  {r['reply_count']:>5}  {r['subject'][:65]}")

    # Anything with replies > 0
    repliers = [r for r in qualified if r["reply_count"] > 0]
    repliers.sort(key=lambda r: -r["reply_count"])
    print(f"\n{'=' * 90}")
    print(f"  STEPS THAT GOT REPLIES  ({len(repliers)} steps)")
    print("=" * 90)
    if repliers:
        print(f"  {'Replies':>7}  {'Sent':>5}  {'Open%':>6}  Subject")
        for r in repliers[:15]:
            print(f"  {r['reply_count']:>7}  {r['sent']:>5}  {r['open_rate']*100:5.1f}%  {r['subject'][:65]}")
    else:
        print("  none")

    # By step number, average open rate
    by_step = defaultdict(list)
    for r in qualified:
        by_step[r["step"]].append(r["open_rate"])
    print(f"\n{'=' * 90}")
    print("  AVG OPEN RATE BY STEP NUMBER")
    print("=" * 90)
    for step in sorted(by_step.keys()):
        rates = by_step[step]
        avg = sum(rates) / len(rates)
        print(f"  Step {step}: {avg*100:5.1f}% open  (n={len(rates)} variants)")


if __name__ == "__main__":
    main()
