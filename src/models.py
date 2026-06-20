"""The shared shape of a finding, passed between the detector, the model review, and the report.

A finding never carries a raw PII value in any field that could be logged or shown in a report;
`snippet` holds masked or contextual text only.
"""

from dataclasses import dataclass


@dataclass
class Finding:
    """One thing the screener noticed.

    Attributes:
        type: What kind of thing (e.g. "email", "student_name", "forums_groups_chat").
        label: "privacy" (COPPA / FERPA) or "policy" (district board policy).
        snippet: Masked or contextual text. Never a raw identifier.
        start: Character offset in the source text. Local use only; -1 if not applicable.
        end: End character offset. Local use only; -1 if not applicable.
        why: Short explanation for the human reviewer.
        suggested_rewrite: A proposed rewrite for privacy gray areas; None for policy findings.
        source: "local" (deterministic layer) or "model" (review layer).
        confidence: "high", "medium", or "low".
    """

    type: str
    label: str
    snippet: str
    start: int = -1
    end: int = -1
    why: str = ""
    suggested_rewrite: str | None = None
    source: str = "local"
    confidence: str = "high"


@dataclass
class ScreenResult:
    """The result of one screening run. Carries findings for review; applies nothing.

    Attributes:
        findings: All findings, local and model, for the human to review.
        masked_text: The fully-masked text. Used only as the model boundary artifact — it is
            not your cleaned copy. The cleaned copy is produced later, from approvals only.
        model_ran: Whether the model review step actually ran.
        notice: A human-readable note when the model step was skipped (no key, network error).
    """

    findings: list["Finding"]
    masked_text: str
    model_ran: bool
    notice: str = ""
