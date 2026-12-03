"""Provider calls used to analyze already-collected research material."""

from __future__ import annotations

import json
import os
from urllib.request import Request, urlopen


def analyze_source(claim: str, source: dict[str, str]) -> dict:
    """Ask an OpenAI-compatible chat-completions endpoint about one source."""
    api_key = os.environ["OPENAI_API_KEY"]
    base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("OPENAI_MODEL", "gpt-6-luna")
    prompt = {
        "claim": claim,
        "source_title": source["title"],
        "source_url": source["url"],
        "source_text": source["text"],
    }
    payload = {
        "model": model,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "Compare this source with the claim using only the supplied text. "
                    "Return JSON with label, passages, and notes. label must be supports, "
                    "disputes, mixed, or not_addressed. passages is an array of objects "
                    "with stance (supports or disputes) and quote. Every quote must be an "
                    "exact, contiguous excerpt copied character-for-character from "
                    "source_text. Before returning, check that every quote occurs verbatim "
                    "in source_text. Do not shorten or reconstruct a sentence. For mixed, give "
                    "at least one passage for each stance. Use not_addressed when the text "
                    "does not speak to the claim. Lack of evidence is not disagreement. "
                    "Do not infer findings from a title or outside knowledge."
                ),
            },
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ],
    }
    request = Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "deep-research-cli/0.1",
        },
        method="POST",
    )
    with urlopen(request, timeout=90) as response:
        result = json.load(response)
    content = result["choices"][0]["message"]["content"]
    return json.loads(content)
