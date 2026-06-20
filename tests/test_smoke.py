"""Smoke tests for the scaffold. These pass now and prove the harness is wired correctly."""

import pytest

from src.config import load_config, get_api_key
from src.guardrails import assert_no_raw_values, PrivacyBoundaryError
from src.models import Finding


def test_config_loads_with_expected_keys():
    config = load_config()
    for key in ("model_name", "placeholders", "policy_flags"):
        assert key in config


def test_api_key_lookup_does_not_crash():
    # Returns the key or None; either is fine. Just must not raise.
    get_api_key()


def test_finding_carries_a_label():
    f = Finding(type="email", label="privacy", snippet="[[EMAIL]]")
    assert f.label in ("privacy", "policy")


def test_guardrail_passes_clean_text():
    assert assert_no_raw_values("safe [[EMAIL]] text", raw_values=["jane@example.com"]) is True


def test_guardrail_blocks_a_leak():
    with pytest.raises(PrivacyBoundaryError):
        assert_no_raw_values("oops jane@example.com slipped through", raw_values=["jane@example.com"])
