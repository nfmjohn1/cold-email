"""Minimal Perplexity API client. Uses the `sonar` online model by default —
cheap (~$1/1M tokens) and web-aware. Returns JSON-parsed responses."""
from __future__ import annotations

import json
import os
import re
import time
from typing import Any

import requests
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://api.perplexity.ai"
DEFAULT_MODEL = "sonar-pro"


class PerplexityClient:
    def __init__(self, api_key: str | None = None, model: str = DEFAULT_MODEL):
        self.api_key = api_key or os.getenv("PERPLEXITY_API_KEY")
        if not self.api_key:
            raise RuntimeError(
                "PERPLEXITY_API_KEY missing. Add it to .env in this folder."
            )
        self.model = model

    def chat(self, prompt: str, system: str | None = None, max_tokens: int = 800) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        body = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.2,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        for attempt in range(3):
            r = requests.post(
                f"{BASE_URL}/chat/completions",
                json=body,
                headers=headers,
                timeout=60,
            )
            if r.status_code == 429:
                time.sleep(2 ** attempt)
                continue
            try:
                r.raise_for_status()
            except requests.HTTPError:
                raise RuntimeError(
                    f"perplexity error: {r.status_code} {r.text[:400]}"
                ) from None
            return r.json()["choices"][0]["message"]["content"]
        raise RuntimeError("perplexity rate-limited after 3 attempts")

    def chat_json(self, prompt: str, system: str | None = None) -> dict[str, Any]:
        """Calls chat() and parses the response as JSON, tolerating ```json blocks."""
        raw = self.chat(prompt, system=system)
        # Strip optional code fences and any preamble
        cleaned = re.sub(r"^```(?:json)?\s*", "", raw.strip(), flags=re.MULTILINE)
        cleaned = re.sub(r"\s*```$", "", cleaned, flags=re.MULTILINE)
        # Find the outermost JSON object
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1:
            raise ValueError(f"no JSON object in response: {raw[:300]}")
        return json.loads(cleaned[start : end + 1])
