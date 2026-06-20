"""Tests for the model review step that need no live API key.

The live round-trip is covered by scenario 2 in test_scenarios.py (skipped unless a key is set)
and by scripts/smoke_review.py. Here we verify everything around the call.
"""

import pytest

from src.config import load_config
import src.review as review
from src.review import _build_config, _parse, review_masked
from src.guardrails import PrivacyBoundaryError

CONFIG = load_config()

SAMPLE_REPLY = """
{"findings": [
  {"type": "quasi_identifier", "label": "privacy",
   "snippet": "the new student from Japan",
   "why": "Re-identifies a specific student without naming them.",
   "suggested_rewrite": "a student", "confidence": "medium"},
  {"type": "forums_groups_chat", "label": "policy",
   "snippet": "the class channel",
   "why": "Directs students to an online chat space.", "confidence": "high"}
]}
"""


def test_build_config_is_valid_against_the_sdk():
    cfg = _build_config("some instructions", CONFIG)
    assert cfg.response_mime_type == "application/json"
    assert cfg.system_instruction == "some instructions"


def test_parse_reads_findings_and_marks_them_from_the_model():
    findings = _parse(SAMPLE_REPLY)
    assert len(findings) == 2
    assert all(f.source == "model" for f in findings)
    privacy = next(f for f in findings if f.label == "privacy")
    assert privacy.suggested_rewrite == "a student"


def test_parse_tolerates_code_fences():
    fenced = "```json\n" + SAMPLE_REPLY + "\n```"
    assert len(_parse(fenced)) == 2


def test_parse_returns_empty_on_bad_json():
    assert _parse("this is not json") == []


def test_guardrail_fires_before_any_call(monkeypatch):
    """If a raw value is still present, review_masked raises BEFORE contacting the model."""
    def must_not_run(*args, **kwargs):
        raise AssertionError("the model was called despite a raw value being present")

    monkeypatch.setattr(review, "_call_model", must_not_run)

    leaky = "Reminder for jane@example.org about the test."
    with pytest.raises(PrivacyBoundaryError):
        review_masked(leaky, "instructions", CONFIG, api_key="unused",
                      raw_values=["jane@example.org"])
