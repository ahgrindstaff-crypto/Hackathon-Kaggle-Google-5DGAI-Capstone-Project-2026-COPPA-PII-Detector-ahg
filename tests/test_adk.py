"""Tests for the ADK agent wrapper. Skipped if google-adk isn't installed, so the core tool's
test suite stays runnable without the heavier agent dependency.
"""

import importlib.util
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("google.adk") is None, reason="google-adk not installed"
)


def test_root_agent_is_sequential_with_two_steps():
    import coppa_agent.agent as a

    assert a.root_agent.name == "coppa_screener"
    assert [s.name for s in a.root_agent.sub_agents] == ["local_mask", "review_agent"]
    assert a.review_agent.before_model_callback is not None


def test_boundary_guard_blocks_a_leak_and_passes_masked():
    from google.genai import types
    import coppa_agent.agent as a

    ctx = SimpleNamespace(state={"raw_values": ["jane@x.org"]})

    leaky = SimpleNamespace(
        contents=[types.Content(role="user", parts=[types.Part(text="contact jane@x.org")])]
    )
    assert a.boundary_guard(ctx, leaky) is not None  # blocked

    clean = SimpleNamespace(
        contents=[types.Content(role="user", parts=[types.Part(text="contact [[EMAIL]]")])]
    )
    assert a.boundary_guard(ctx, clean) is None  # allowed
