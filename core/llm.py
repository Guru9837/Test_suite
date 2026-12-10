"""LLM wrapper: OpenAI-compatible Chat Completions (works with OpenAI, Groq, Gemini, OpenRouter...)."""
from __future__ import annotations

import json
import os
from typing import Any


def ask_json(system: str, prompt: str, max_tokens: int = 1800) -> dict[str, Any] | None:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    try:
        from openai import OpenAI

        # The SDK automatically reads OPENAI_BASE_URL if you set it.
        client = OpenAI(
            api_key=api_key,
            timeout=float(os.getenv("OPENAI_TIMEOUT_SECONDS", "60")),
            max_retries=2,
        )
        response = client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "llama-3.3-70b-versatile"),
            messages=[
                {"role": "system", "content": system.strip()
                 + "\nReturn exactly one valid JSON object. No Markdown fences. No text outside the JSON."},
                {"role": "user", "content": "Respond with a JSON object only.\n\n" + prompt},
            ],
            response_format={"type": "json_object"},
            max_tokens=max(256, int(max_tokens)),
        )
        choice = response.choices[0]
        if choice.finish_reason == "length":
            return {"_llm_error": "Response was cut off (hit max_tokens). Increase max_tokens if needed."}
        content = (choice.message.content or "").strip()
        if not content:
            return {"_llm_error": "The model returned an empty response."}
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            return {"_llm_error": f"Invalid JSON ({exc.msg} at char {exc.pos}): {content[:300]!r}"}
        if not isinstance(parsed, dict):
            return {"_llm_error": "Top-level JSON value was not an object."}
        return parsed
    except Exception as exc:
        return {"_llm_error": f"{type(exc).__name__}: {exc}"}
