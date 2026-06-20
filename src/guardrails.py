"""Guardrails: hard checks that run as code, not as a request to the model to behave.

The load-bearing one is the privacy boundary: no raw detected value may ever be placed in text
that leaves the machine, or written to a log or report. This is enforced here, deterministically,
so it does not depend on the model or the prompt.
"""


class PrivacyBoundaryError(Exception):
    """Raised when raw PII would cross the privacy boundary (to the model, a log, or output)."""


def assert_no_raw_values(outbound_text: str, raw_values: list[str]) -> bool:
    """Fail loudly if any raw detected value appears in text about to leave the machine.

    Call this on anything headed to the model, a log, or an output file. If a raw value is
    present, masking failed somewhere upstream and we must stop rather than leak it.

    Args:
        outbound_text: The text about to cross the boundary (e.g. the prompt sent to Gemini).
        raw_values: The raw detected values that must never appear in outbound text.

    Returns:
        True if the text is clean.

    Raises:
        PrivacyBoundaryError: If any raw value is found in the outbound text.
    """
    leaked = [v for v in raw_values if v and v in outbound_text]
    if leaked:
        raise PrivacyBoundaryError(
            f"Blocked: {len(leaked)} raw value(s) would have crossed the privacy boundary. "
            "Masking failed upstream."
        )
    return True
