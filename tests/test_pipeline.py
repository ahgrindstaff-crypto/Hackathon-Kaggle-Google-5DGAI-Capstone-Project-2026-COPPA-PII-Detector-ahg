"""Pipeline orchestration tests: graceful degradation, and that a leak is never downgraded."""

import pytest

from src.config import load_config
import src.pipeline as pipeline
from src.guardrails import PrivacyBoundaryError

CONFIG = load_config()


def test_pipeline_degrades_on_model_error(monkeypatch):
    """A network/API error during review becomes a notice; local findings still come back."""
    def boom(*args, **kwargs):
        raise RuntimeError("network down")

    monkeypatch.setattr(pipeline, "review_masked", boom)

    result = pipeline.screen("Email me at teacher@example.org", CONFIG, roster=[], api_key="fake-key")
    assert result.model_ran is False
    assert "skipped" in result.notice.lower()
    assert any(f.source == "local" for f in result.findings)


def test_pipeline_does_not_swallow_a_leak(monkeypatch):
    """If review raises a PrivacyBoundaryError, the pipeline re-raises rather than continuing."""
    def leak(*args, **kwargs):
        raise PrivacyBoundaryError("a raw value reached the boundary")

    monkeypatch.setattr(pipeline, "review_masked", leak)

    with pytest.raises(PrivacyBoundaryError):
        pipeline.screen("anything", CONFIG, roster=[], api_key="fake-key")
