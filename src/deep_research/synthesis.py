"""OpenAI-compatible synthesis endpoint integration."""

from __future__ import annotations

import json
import os
import re
import urllib.request


def configured() -> bool:
    return bool(os.getenv("OPENAI_API_KEY"))


def synthesize(topic: str, sources: list[dict[str, str]]) -> str:
    """Ask a configured OpenAI-compatible chat completions endpoint to synthesize evidence."""
    api_key = os.environ["OPENAI_API_KEY"]
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    evidence = "\n\n".join(
        f"[{i}] {source['title']} — {source['url']}\n{source['text'][:5000]}"
        for i, source in enumerate(sources, 1)
    )
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": "Write a concise research briefing answering the question. Use only the supplied sources. Cite every factual claim with the matching numbered citation such as [1]. Do not invent facts. Clearly state when the sources do not establish a conclusion."},
            {"role": "user", "content": f"Question: {topic}\n\nSources:\n{evidence}"},
        ],
    }
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        result = json.loads(response.read().decode("utf-8"))
    content = result["choices"][0]["message"]["content"].strip()
    citations = [int(number) for number in re.findall(r"\[(\d+)\]", content)]
    if not citations:
        raise ValueError("The model returned no numbered source citations")
    invalid = sorted({number for number in citations if number < 1 or number > len(sources)})
    if invalid:
        raise ValueError(f"The model cited unavailable source number(s): {invalid}")
    return content
