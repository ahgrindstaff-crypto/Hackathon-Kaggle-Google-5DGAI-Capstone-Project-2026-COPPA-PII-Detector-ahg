"""Tests for app.py. The page logic is plain functions, so it tests without launching a server.

These rely on regex-detectable items (email, phone) so they don't depend on a roster file or
the spaCy model being present.
"""

import importlib.util

import pytest

from src.config import load_config
from app import (
    screen_input,
    privacy_choices,
    policy_markdown,
    _selected_indices,
    apply_selection,
)

CONFIG = load_config()


def test_screen_input_splits_privacy_and_policy():
    data = screen_input(
        "Email j@school.org. Join our class Discord.", file_path=None, config=CONFIG, api_key=""
    )
    assert any(f.type == "email" for f in data["privacy"])
    assert any(f.type == "forums_groups_chat" for f in data["policy"])
    assert data["model_ran"] is False
    assert data["notice"]


def test_choices_and_indices_round_trip():
    data = screen_input("Call 913-555-0142 or email a@b.org.", None, CONFIG, api_key="")
    choices = privacy_choices(data["privacy"])
    assert choices
    assert _selected_indices(choices) == list(range(len(choices)))


def test_apply_selection_masks_only_selected():
    text = "Email a@school.org or call 913-555-0142."
    data = screen_input(text, None, CONFIG, api_key="")
    choices = privacy_choices(data["privacy"])
    email_choice = [c for c, f in zip(choices, data["privacy"]) if f.type == "email"]
    cleaned, _ = apply_selection(email_choice, text, data["privacy"])
    assert CONFIG["placeholders"]["email"] in cleaned
    assert "a@school.org" not in cleaned
    assert "913-555-0142" in cleaned  # phone wasn't selected, so it stays


def test_report_has_no_raw_values():
    text = "Email a@school.org or call 913-555-0142."
    data = screen_input(text, None, CONFIG, api_key="")
    _, report = apply_selection([], text, data["privacy"])
    assert "a@school.org" not in report
    assert "913-555-0142" not in report


def test_policy_markdown_lists_flags():
    data = screen_input(
        "Join our Discord and sign up using your full name.", None, CONFIG, api_key=""
    )
    assert "Policy flags" in policy_markdown(data["policy"])


@pytest.mark.skipif(importlib.util.find_spec("gradio") is None, reason="gradio not installed")
def test_build_ui_constructs():
    from app import build_ui

    assert build_ui() is not None
