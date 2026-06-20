"""Masking and applying approved fixes.

mask() replaces each privacy finding's span with its placeholder token, working back-to-front so
earlier offsets stay valid. Policy findings are flag-only and are left in place. The returned
placeholder_map stays on this machine; it is never sent anywhere.
"""

from .models import Finding


def mask(text: str, findings: list[Finding], placeholders: dict) -> tuple[str, dict]:
    """Replace detected privacy spans with typed placeholders.

    Args:
        text: The raw input text.
        findings: Findings from the detector (with character offsets for privacy items).
        placeholders: Map of finding type to placeholder token, from config.

    Returns:
        (masked_text, placeholder_map). placeholder_map maps each placeholder back to the raw
        value it replaced, for local use only.
    """
    # Only privacy findings with a real span get masked; policy findings are flag-only.
    spans = [f for f in findings if f.label == "privacy" and f.start >= 0 and f.end > f.start]
    spans.sort(key=lambda f: f.start, reverse=True)  # back-to-front keeps offsets valid

    placeholder_map: dict = {}
    masked = text
    for f in spans:
        token = placeholders.get(f.type, f"[[{f.type.upper()}]]")
        raw = masked[f.start : f.end]
        placeholder_map.setdefault(token, []).append(raw)
        masked = masked[: f.start] + token + masked[f.end :]
    return masked, placeholder_map


def apply_approved(text: str, approved: list[Finding]) -> str:
    """Produce the clean output copy by applying ONLY the findings the human approved.

    With an empty list, the text is returned unchanged — that is the approval gate: nothing
    changes until you say so.

    Two kinds of approved findings are applied:
      - Findings with offsets (the local privacy detections): the span is replaced with its
        placeholder, or with an approved rewrite if one was set. Applied back-to-front so
        offsets stay valid.
      - Findings without offsets but with a snippet and an approved rewrite (model suggestions):
        the snippet text is replaced with the rewrite, if it is found.

    Args:
        text: The original text.
        approved: The findings the human approved for change. May be empty.

    Returns:
        The cleaned text.
    """
    result = text

    offset_based = sorted(
        [f for f in approved if f.start >= 0 and f.end > f.start],
        key=lambda f: f.start,
        reverse=True,
    )
    for f in offset_based:
        replacement = f.suggested_rewrite or f.snippet
        result = result[: f.start] + replacement + result[f.end :]

    for f in approved:
        if f.start < 0 and f.suggested_rewrite and f.snippet and f.snippet in result:
            result = result.replace(f.snippet, f.suggested_rewrite)

    return result
