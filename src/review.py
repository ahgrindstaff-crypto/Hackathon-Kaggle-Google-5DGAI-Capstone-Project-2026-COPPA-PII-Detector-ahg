"""The model review step. Operates on MASKED text only.

google.genai is imported lazily inside the call so the package still imports without the SDK,
and the import cost is only paid when a real review runs. Before any request, the privacy-
boundary guardrail runs: if a raw value is still present, this raises instead of sending it.

The work is split so it can be verified without a live API key:
  _build_config  -> builds the request config (no network)
  _call_model    -> the one function that actually talks to Gemini (needs key + network)
  _parse         -> turns the JSON reply into Finding objects (no network)
  review_masked  -> guardrail, then _call_model, then _parse
"""

import json

from .guardrails import assert_no_raw_values
from .models import Finding

# The shape we require Gemini to return. Structured output: the model must fill this schema,
# so we get JSON we can parse instead of prose we have to scrape.
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string"},
                    "label": {"type": "string", "enum": ["privacy", "policy"]},
                    "snippet": {"type": "string"},
                    "why": {"type": "string"},
                    "suggested_rewrite": {"type": "string"},
                    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                },
                "required": ["type", "label", "snippet", "why", "confidence"],
            },
        },
    },
    "required": ["findings"],
}


def _build_config(instructions: str, config: dict):
    """Build the GenerateContentConfig for the request. No network; importable check only."""
    from google.genai import types

    return types.GenerateContentConfig(
        system_instruction=instructions,
        response_mime_type="application/json",
        response_schema=RESPONSE_SCHEMA,
        temperature=0,  # deterministic: a screener should not get creative
    )


def _call_model(masked_text: str, instructions: str, config: dict, api_key: str) -> str:
    """The only function that talks to Gemini. Returns the raw JSON reply as a string."""
    from google import genai

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=config.get("model_name", "gemini-2.5-flash"),
        contents=masked_text,
        config=_build_config(instructions, config),
    )
    return response.text


def _parse(reply_text: str) -> list[Finding]:
    """Turn Gemini's JSON reply into Finding objects. Tolerant of stray code fences."""
    cleaned = reply_text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        data = json.loads(cleaned)
    except (json.JSONDecodeError, AttributeError):
        return []

    findings: list[Finding] = []
    for item in data.get("findings", []):
        findings.append(
            Finding(
                type=item.get("type", "unknown"),
                label=item.get("label", "privacy"),
                snippet=item.get("snippet", ""),
                why=item.get("why", ""),
                suggested_rewrite=item.get("suggested_rewrite") or None,
                source="model",
                confidence=item.get("confidence", "medium"),
            )
        )
    return findings


def review_masked(
    masked_text: str,
    instructions: str,
    config: dict,
    api_key: str,
    raw_values: list[str] | None = None,
) -> list[Finding]:
    """Send masked text to Gemini and return its findings.

    Args:
        masked_text: Text that has already had all direct identifiers masked.
        instructions: The contents of instructions.md (the review rules).
        config: Settings from config.yaml.
        api_key: The Gemini API key.
        raw_values: Optional list of raw values that must not appear in masked_text. If given,
            the privacy boundary is checked here before any request is sent.

    Returns:
        Findings produced by the model (source="model"). Empty list if none or on a parse error.

    Raises:
        PrivacyBoundaryError: If raw_values were supplied and any appears in masked_text.
    """
    if raw_values:
        assert_no_raw_values(masked_text, raw_values)  # stop before the call, never after
    reply = _call_model(masked_text, instructions, config, api_key)
    return _parse(reply)
