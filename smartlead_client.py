"""SmartLead API client for Hire Dimensions cold email automation."""
from __future__ import annotations

import os
import time
from typing import Any, Iterator

import requests
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://server.smartlead.ai/api/v1"


class SmartLeadClient:
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.getenv("SMARTLEAD_API_KEY")
        if not self.api_key:
            raise RuntimeError(
                "SMARTLEAD_API_KEY missing. Add it to .env in this folder."
            )

    def _request(
        self,
        method: str,
        path: str,
        params: dict | None = None,
        json_body: dict | None = None,
    ) -> Any:
        params = {**(params or {}), "api_key": self.api_key}
        for attempt in range(3):
            r = requests.request(
                method,
                f"{BASE_URL}{path}",
                params=params,
                json=json_body,
                timeout=60,
            )
            if r.status_code == 429:
                # rate-limited, exponential backoff
                time.sleep(2 ** attempt)
                continue
            try:
                r.raise_for_status()
            except requests.HTTPError:
                raise RuntimeError(
                    f"{method} {path} failed: {r.status_code} {r.text[:500]}"
                ) from None
            if not r.text or not r.text.strip():
                return {}
            try:
                return r.json()
            except ValueError:
                # Some endpoints (DELETE in particular) return empty/non-JSON bodies on success
                return {}
        raise RuntimeError(f"{method} {path} rate-limited after 3 attempts")

    # -------- read --------

    def list_campaigns(self) -> list[dict]:
        return self._request("GET", "/campaigns/")

    def get_campaign(self, campaign_id: int) -> dict:
        return self._request("GET", f"/campaigns/{campaign_id}")

    def get_sequence(self, campaign_id: int) -> list[dict]:
        return self._request("GET", f"/campaigns/{campaign_id}/sequences")

    def get_email_accounts(self, campaign_id: int) -> list[dict]:
        return self._request("GET", f"/campaigns/{campaign_id}/email-accounts")

    def iter_leads(
        self, campaign_id: int, page_size: int = 100
    ) -> Iterator[dict]:
        """Yield every lead-mapping for a campaign, paginating transparently."""
        offset = 0
        while True:
            page = self._request(
                "GET",
                f"/campaigns/{campaign_id}/leads",
                params={"offset": offset, "limit": page_size},
            )
            data = page.get("data", []) if isinstance(page, dict) else []
            if not data:
                return
            for row in data:
                yield row
            if len(data) < page_size:
                return
            offset += page_size

    # -------- write --------

    def create_campaign(self, name: str, client_id: int | None = None) -> dict:
        body: dict = {"name": name}
        if client_id is not None:
            body["client_id"] = client_id
        return self._request("POST", "/campaigns/create", json_body=body)

    def update_schedule(self, campaign_id: int, cron: dict) -> dict:
        """cron shape: {tz, days, startHour, endHour, minTimeBtwnEmails, maxNewLeadsPerDay}."""
        return self._request(
            "POST",
            f"/campaigns/{campaign_id}/schedule",
            json_body=cron,
        )

    def update_settings(self, campaign_id: int, settings: dict) -> dict:
        return self._request(
            "POST",
            f"/campaigns/{campaign_id}/settings",
            json_body=settings,
        )

    def assign_email_accounts(
        self, campaign_id: int, email_account_ids: list[int]
    ) -> dict:
        return self._request(
            "POST",
            f"/campaigns/{campaign_id}/email-accounts",
            json_body={"email_account_ids": email_account_ids},
        )

    def save_sequence(self, campaign_id: int, sequences: list[dict]) -> dict:
        return self._request(
            "POST",
            f"/campaigns/{campaign_id}/sequences",
            json_body={"sequences": sequences},
        )

    def delete_lead_from_campaign(self, campaign_id: int, lead_id: int) -> dict:
        """Remove a single lead from a campaign. Lead remains globally in the
        account; it just won't be sent emails by this campaign."""
        return self._request("DELETE", f"/campaigns/{campaign_id}/leads/{lead_id}")

    def add_leads(
        self,
        campaign_id: int,
        leads: list[dict],
        ignore_duplicates_in_other_campaigns: bool = False,
    ) -> dict:
        body = {
            "lead_list": leads,
            "settings": {
                "ignore_global_block_list": False,
                "ignore_unsubscribe_list": False,
                "ignore_community_bounce_list": False,
                "ignore_duplicate_leads_in_other_campaign": ignore_duplicates_in_other_campaigns,
            },
        }
        return self._request(
            "POST", f"/campaigns/{campaign_id}/leads", json_body=body
        )
