"""ADK agent for the COPPA / PII screener.

The architecture is a SequentialAgent, chosen so the privacy boundary is structural rather than
a matter of trust:

  1. LocalMaskAgent - a custom, NON-LLM agent. It runs the deterministic detector and masker on
     this machine and writes the masked text, the raw values it removed, and a finding summary
     into session state. There is no model in this step, so the raw document cannot reach one.

  2. review_agent - an LlmAgent (Gemini). Its instruction reads ONLY {masked_text} from state.
     A before_model_callback (boundary_guard) re-checks, right before the call, that no raw value
     is present in the outgoing request, and blocks the call if one somehow is. That callback is
     the security feature, expressed the ADK-idiomatic way.

root_agent runs the two in sequence. Run it with:  adk web   (or)  adk run coppa_agent
"""

from typing import AsyncGenerator, Optional

from google.adk.agents import BaseAgent, LlmAgent, SequentialAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.adk.models import LlmRequest, LlmResponse
from google.genai import types

from src.config import PROJECT_ROOT, load_config
from src.detector import detect, load_roster
from src.redactor import mask

_CONFIG = load_config()
_INSTRUCTIONS = (PROJECT_ROOT / "instructions.md").read_text(encoding="utf-8")


class LocalMaskAgent(BaseAgent):
    """Deterministic, on-machine masking. No LLM, no network. Writes results to state."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        raw_text = ""
        if ctx.user_content and ctx.user_content.parts:
            raw_text = "".join(p.text or "" for p in ctx.user_content.parts)

        roster = load_roster(_CONFIG)
        findings = detect(raw_text, _CONFIG, roster)
        masked, placeholder_map = mask(raw_text, findings, _CONFIG.get("placeholders", {}))
        raw_values = [v for values in placeholder_map.values() for v in values]
        summary = "; ".join(f"{f.type} [{f.label}]" for f in findings) or "no local findings"

        yield Event(
            author=self.name,
            actions=EventActions(
                state_delta={
                    "masked_text": masked,
                    "raw_values": raw_values,
                    "local_findings": summary,
                }
            ),
        )


def boundary_guard(
    callback_context: CallbackContext, llm_request: LlmRequest
) -> Optional[LlmResponse]:
    """Security guardrail: block the model call if any raw value is in the outgoing request."""
    raw_values = callback_context.state.get("raw_values") or []
    outgoing = ""
    for content in llm_request.contents or []:
        for part in content.parts or []:
            outgoing += part.text or ""

    leaked = [v for v in raw_values if v and v in outgoing]
    if leaked:
        return LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part(text="BLOCKED: a raw identifier reached the boundary; review halted.")],
            )
        )
    return None


review_agent = LlmAgent(
    name="review_agent",
    model=_CONFIG.get("model_name", "gemini-2.5-flash"),
    instruction=(
        _INSTRUCTIONS
        + "\n\nReview ONLY the masked text below. Return JSON as instructed.\n\n"
        + "Local layer already found: {local_findings}\n\nMASKED TEXT:\n{masked_text}"
    ),
    before_model_callback=boundary_guard,
    output_key="model_findings",
)


root_agent = SequentialAgent(
    name="coppa_screener",
    sub_agents=[LocalMaskAgent(name="local_mask"), review_agent],
)
