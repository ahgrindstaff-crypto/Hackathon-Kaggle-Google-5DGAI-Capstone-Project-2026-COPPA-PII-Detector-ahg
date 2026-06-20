"""The spec's Given/When/Then scenarios as tests.

Phase 3 implements the local-detector scenarios. Scenarios that need the model (2) or the
review UI (3, 4) stay skipped until their phase.
"""

import socket

import pytest

from src.config import load_config
from src.detector import detect, _get_nlp
from src.redactor import mask, apply_approved
from src.pipeline import screen
from src.guardrails import assert_no_raw_values

CONFIG = load_config()
PLACEHOLDERS = CONFIG["placeholders"]


def test_scenario_01_direct_identifier_happy_path():
    """Email + roster name are detected locally, masked, and never sent to the model."""
    text = "Email Jamie Rivera at jamie.r@school.org about the assignment."
    findings = detect(text, CONFIG, roster=["Jamie Rivera"])
    types = {f.type for f in findings}
    assert "email" in types and "name" in types

    masked, _ = mask(text, findings, PLACEHOLDERS)
    assert PLACEHOLDERS["email"] in masked
    assert PLACEHOLDERS["name"] in masked
    assert "jamie.r@school.org" not in masked
    assert "Jamie Rivera" not in masked
    # The privacy boundary holds: no raw value would reach the model.
    assert assert_no_raw_values(masked, ["jamie.r@school.org", "Jamie Rivera"]) is True


def test_scenario_05_false_positive_human_decides():
    """A phone-shaped string in sample code is surfaced as a finding (kept/removed is the
    human's call in Phase 5), not silently dropped."""
    text = "In the demo, set phone = '5551234567' as a variable."
    findings = detect(text, CONFIG, roster=[])
    assert any(f.type == "phone" for f in findings)


def test_scenario_06_clean_document():
    """A clean document produces no findings."""
    text = "a loop repeats a block of code until a condition is met."
    assert detect(text, CONFIG, roster=[]) == []


def test_scenario_07_roster_stays_local():
    """A roster name is masked out; the raw name never survives into the masked text."""
    text = "Great work today, Jamie Rivera."
    findings = detect(text, CONFIG, roster=["Jamie Rivera"])
    masked, _ = mask(text, findings, PLACEHOLDERS)
    assert "Jamie Rivera" not in masked
    assert assert_no_raw_values(masked, ["Jamie Rivera"]) is True


@pytest.mark.skipif(_get_nlp() is None, reason="spaCy model not installed")
def test_scenario_08_name_not_on_roster():
    """spaCy detects an off-roster name locally (runs once the real model is installed)."""
    text = "Please ask Maria Gonzalez to share her notes."
    findings = detect(text, CONFIG, roster=[])  # empty roster: spaCy must catch it
    assert any(f.type == "name" for f in findings)


def test_scenario_08_spacy_branch_logic(monkeypatch):
    """Model-free proof of the same logic: a PERSON entity becomes a name finding.

    Uses a blank pipeline with a rule, so it verifies our integration code on any machine,
    even before the full spaCy model is downloaded.
    """
    import spacy
    import src.detector as detector_module

    nlp = spacy.blank("en")
    ruler = nlp.add_pipe("entity_ruler")
    ruler.add_patterns([{"label": "PERSON", "pattern": "Maria Gonzalez"}])
    monkeypatch.setattr(detector_module, "_NLP", nlp)
    monkeypatch.setattr(detector_module, "_NLP_TRIED", True)

    findings = detect("Please ask Maria Gonzalez to share her notes.", CONFIG, roster=[])
    assert any(f.type == "name" for f in findings)


def test_scenario_09_forum_or_group():
    """Material pointing students to a chat platform is flagged as a policy finding."""
    text = "Join our class Discord to ask questions after school."
    findings = detect(text, CONFIG, roster=[])
    assert any(f.type == "forums_groups_chat" and f.label == "policy" for f in findings)


def test_scenario_10_full_name_account():
    """A sign-up requiring a full name is flagged as a policy finding."""
    text = "Create an account and sign up using your full name."
    findings = detect(text, CONFIG, roster=[])
    assert any(f.type == "full_name_accounts" and f.label == "policy" for f in findings)


def test_scenario_11_last_name_requested():
    """Asking a student for a last name is flagged as a policy finding."""
    text = "Write your last name at the top of the page."
    findings = detect(text, CONFIG, roster=[])
    assert any(f.type == "last_name_disclosure" and f.label == "policy" for f in findings)


def test_detection_makes_no_network_call(monkeypatch):
    """The privacy promise, proven: with all network blocked, local detection still works."""
    def boom(*args, **kwargs):
        raise OSError("network is disabled during detection")

    monkeypatch.setattr(socket.socket, "connect", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    monkeypatch.setattr(socket, "getaddrinfo", boom)

    findings = detect("Reach me at teacher@example.org", CONFIG, roster=[])
    assert any(f.type == "email" for f in findings)


@pytest.mark.skipif(not __import__("os").environ.get("GEMINI_API_KEY"),
                    reason="needs GEMINI_API_KEY for a live model call")
def test_scenario_02_quasi_identifier_caught_by_model():
    """Live round-trip: masked text goes to the model and parsed Findings come back.

    Runs only when a key is set. Asserts the integration works (a list of model-sourced
    Findings), not a specific model judgment, to avoid flakiness.
    """
    import os
    from pathlib import Path
    from src.review import review_masked

    instructions = (Path(__file__).resolve().parent.parent / "instructions.md").read_text()
    masked = ("Reminder for [[STUDENT_NAME]]: the new student who just moved here from Japan "
              "should sit up front. Post your project in the class channel.")
    findings = review_masked(masked, instructions, CONFIG, os.environ["GEMINI_API_KEY"])
    assert isinstance(findings, list)
    assert all(f.source == "model" for f in findings)


def test_scenario_03_approval_gate_holds():
    """Nothing is altered until each finding is approved; any can be skipped."""
    text = "Email Jamie Rivera at jamie.r@school.org."
    result = screen(text, CONFIG, roster=["Jamie Rivera"], api_key="")  # no model

    # Empty approvals => output is unchanged. This is the gate.
    assert apply_approved(text, []) == text

    # Approve only the email; the name was not approved, so it stays.
    email = next(f for f in result.findings if f.type == "email")
    out = apply_approved(text, [email])
    assert PLACEHOLDERS["email"] in out
    assert "jamie.r@school.org" not in out
    assert "Jamie Rivera" in out


def test_scenario_04_no_key_or_no_network():
    """Local detection still runs; the model step is skipped with a clear notice."""
    text = "Email Jamie Rivera at jamie.r@school.org."
    result = screen(text, CONFIG, roster=["Jamie Rivera"], api_key="")  # force no key
    assert result.model_ran is False
    assert result.notice  # a clear, non-empty notice
    assert any(f.source == "local" for f in result.findings)  # local layer still produced findings
