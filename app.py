"""The local web page (Gradio). Human-in-the-loop review lives here.

Run it from the project root:
    python app.py
then open the local URL it prints.

The real work is in plain functions (screen_input, apply_selection, ...) so it can be tested
without launching anything. gradio is imported only inside build_ui(), so the rest of the tool
runs without it.

The roster is never loaded through the browser. The detector reads roster.local.txt from disk
on its own, so student names never pass through the web page.
"""

from pathlib import Path

from src.config import load_config
from src.pipeline import screen
from src.redactor import apply_approved
from src.models import Finding


# --- Plain, testable logic ---------------------------------------------------


def _read_input(pasted_text: str, file_path: str | None) -> str:
    """Use the uploaded file's contents if given, otherwise the pasted text."""
    if file_path:
        return Path(file_path).read_text(encoding="utf-8")
    return pasted_text or ""


def screen_input(
    pasted_text: str,
    file_path: str | None,
    config: dict | None = None,
    api_key: str | None = None,
) -> dict:
    """Run a screening and split findings into privacy (maskable) and policy (advisory)."""
    config = config or load_config()
    text = _read_input(pasted_text, file_path)
    result = screen(text, config, api_key=api_key)
    privacy = [f for f in result.findings if f.label == "privacy"]
    policy = [f for f in result.findings if f.label == "policy"]
    return {
        "text": text,
        "privacy": privacy,
        "policy": policy,
        "notice": result.notice,
        "model_ran": result.model_ran,
    }


def privacy_choices(privacy: list[Finding]) -> list[str]:
    """One checkbox label per privacy finding, indexed so we can map back on apply."""
    return [f"{i} \u00b7 {f.type} \u2014 {f.why}" for i, f in enumerate(privacy)]


def policy_markdown(policy: list[Finding]) -> str:
    """Policy findings are flag-only: shown for awareness, never auto-changed."""
    if not policy:
        return "**Policy:** nothing flagged."
    lines = ["**Policy flags** (revise the material yourself \u2014 these are not auto-changed):"]
    for f in policy:
        lines.append(f"- **{f.type}** \u2014 {f.why}")
    return "\n".join(lines)


def _selected_indices(selected: list[str]) -> list[int]:
    out = []
    for s in selected:
        try:
            out.append(int(s.split(" \u00b7")[0]))
        except (ValueError, IndexError):
            pass
    return out


def apply_selection(selected: list[str], text: str, privacy: list[Finding]) -> tuple[str, str]:
    """Apply only the ticked privacy findings; return the cleaned copy and a report."""
    idxs = _selected_indices(selected)
    approved = [privacy[i] for i in idxs if 0 <= i < len(privacy)]
    cleaned = apply_approved(text, approved)
    return cleaned, build_report(privacy, approved)


def build_report(privacy: list[Finding], approved: list[Finding]) -> str:
    """A report listing findings and what was applied. Contains no raw values."""
    lines = [
        "### Screening report",
        f"Privacy findings: {len(privacy)} \u2014 masked {len(approved)}.",
        "",
    ]
    for f in privacy:
        applied = any(f is a for a in approved)
        lines.append(f"- {f.type} ({f.confidence}) \u2014 {'masked' if applied else 'left as-is'}")
    lines.append("")
    lines.append("_This report contains only finding types and placeholders, never raw values._")
    return "\n".join(lines)


# --- Gradio wiring -----------------------------------------------------------


def build_ui():
    """Build the Gradio Blocks app. gradio is imported here so the package stays light."""
    import gradio as gr

    with gr.Blocks(title="COPPA / PII Screener") as demo:
        gr.Markdown(
            "# COPPA / PII Screener\n"
            "Direct identifiers are found and masked **on this machine**; only masked text is "
            "sent to the model. You approve every change. The roster is read locally and never "
            "passes through this page."
        )
        state = gr.State({})

        with gr.Row():
            text_in = gr.Textbox(label="Paste text", lines=10)
            file_in = gr.File(
                label="\u2026or upload a .txt / .md / code file",
                file_types=[".txt", ".md", ".py", ".js", ".html", ".csv"],
                type="filepath",
            )

        screen_btn = gr.Button("Screen", variant="primary")
        notice_md = gr.Markdown()
        privacy_group = gr.CheckboxGroup(label="Privacy findings \u2014 tick the ones to mask", choices=[])
        policy_box = gr.Markdown()
        apply_btn = gr.Button("Apply selected")
        cleaned_out = gr.Textbox(label="Cleaned copy", lines=10)
        report_box = gr.Markdown()

        def on_screen(pasted, file_path):
            data = screen_input(pasted, file_path)
            notice = data["notice"] or ("Model review ran." if data["model_ran"] else "")
            return (
                data,
                gr.update(choices=privacy_choices(data["privacy"]), value=[]),
                policy_markdown(data["policy"]),
                notice,
                "",
                "",
            )

        def on_apply(selected, data):
            if not data:
                return "", "Run a screening first."
            return apply_selection(selected, data["text"], data["privacy"])

        screen_btn.click(
            on_screen,
            inputs=[text_in, file_in],
            outputs=[state, privacy_group, policy_box, notice_md, cleaned_out, report_box],
        )
        apply_btn.click(on_apply, inputs=[privacy_group, state], outputs=[cleaned_out, report_box])

    return demo


def main() -> None:
    build_ui().launch()


if __name__ == "__main__":
    main()
