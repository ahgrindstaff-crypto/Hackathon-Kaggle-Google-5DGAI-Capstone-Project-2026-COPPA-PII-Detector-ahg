"""Run the steps in order. This module orchestrates; the detection logic lives elsewhere.

Sequence:
    1. detector.detect(text)                  -> local findings        (no network)
    2. redactor.mask(text, ...)               -> masked text + raw values it removed
    3. guardrails (inside review_masked)      -> blocks any leak before the call
    4. review.review_masked(masked, ...)      -> model findings, if a key is available
       - no key            -> skip with a clear notice
       - network/API error -> skip with a clear notice (a leak still raises, never skipped)
    5. combine findings and return them for human review -- NOTHING is applied automatically

Applying approved fixes is a separate, explicit step (redactor.apply_approved), called only
after the human approves in the UI.
"""

from pathlib import Path

from .config import PROJECT_ROOT, get_api_key
from .detector import detect
from .guardrails import PrivacyBoundaryError
from .models import ScreenResult
from .redactor import mask
from .review import review_masked


def _read_instructions() -> str:
    return (PROJECT_ROOT / "instructions.md").read_text(encoding="utf-8")


def screen(
    text: str,
    config: dict,
    roster: list[str] | None = None,
    api_key: str | None = None,
) -> ScreenResult:
    """Screen text and return findings for human review. Applies no changes.

    Args:
        text: The raw input text.
        config: Settings from config.yaml.
        roster: Optional student names; loaded from the local file if None.
        api_key: Optional key; read from the environment if None.

    Returns:
        A ScreenResult with combined findings, the masked text, and whether the model ran.

    Raises:
        PrivacyBoundaryError: If masking failed and a raw value would reach the model. This is
            never swallowed — a leak stops the run.
    """
    # 1-2. Local detection and masking (no network).
    local_findings = detect(text, config, roster)
    placeholders = config.get("placeholders", {})
    masked_text, placeholder_map = mask(text, local_findings, placeholders)

    # The raw values the masker removed — the guardrail checks these never reach the model.
    raw_values = [raw for values in placeholder_map.values() for raw in values]

    # 3-4. Model review, if we can run it. Degrade gracefully if not.
    model_findings = []
    model_ran = False
    notice = ""

    key = api_key if api_key is not None else get_api_key()
    if not key:
        notice = "No GEMINI_API_KEY set — ran local detection only; model review skipped."
    else:
        try:
            model_findings = review_masked(
                masked_text, _read_instructions(), config, key, raw_values=raw_values
            )
            model_ran = True
        except PrivacyBoundaryError:
            raise  # a leak is never downgraded to a notice
        except Exception as exc:  # network down, API error, quota, etc.
            notice = f"Model review skipped ({exc.__class__.__name__}); local detection still ran."

    # 5. Combine and return. Nothing is applied.
    return ScreenResult(
        findings=local_findings + model_findings,
        masked_text=masked_text,
        model_ran=model_ran,
        notice=notice,
    )
