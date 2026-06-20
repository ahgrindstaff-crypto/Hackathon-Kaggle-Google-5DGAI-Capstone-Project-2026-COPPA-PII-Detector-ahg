# COPPA / PII Screener

A local-first tool that screens classroom text for student privacy issues (COPPA / FERPA) and
district policy violations, then lets you approve each fix before anything changes.

Built against `coppa_screener_spec.md`. The spec is the source of truth; this code is written
to match it.

## The one idea that shapes everything

A tool that screens for student PII must not send that PII to a model to find it — or the tool
is the leak. So detection of direct identifiers (names, emails, phones, IDs) happens entirely
on your machine, with no network call. The model only ever sees text that has already been
masked, and only for the judgment calls pattern matching can't make.

That means the part that touches student data installs nothing extra and works offline.

## Architecture

![Architecture](docs/architecture.png)

Local detection and masking run on your machine; only masked text crosses the privacy boundary
to the model; you approve every change before a cleaned copy and report are produced. The same
engine runs as a Gradio web page and as a Google ADK agent.

## Findings come in two kinds

- privacy — from COPPA / FERPA. Federal; the same in any district.
- policy — from your district's board policy and acceptable-use rules. Set in `config.yaml`,
  so a colleague in another district can adjust them without touching the privacy core.

## Project layout

```
coppa_screener/
  README.md            this file
  instructions.md      the rules the model follows when reviewing masked text
  config.yaml          settings: model, roster file, ID format, placeholders, policy flags
  requirements.txt     dependencies
  roster.example.txt   sample roster format (your real one is roster.local.txt, never shared)
  src/
    config.py          loads config.yaml and the API key from the environment
    detector.py        LOCAL detection: patterns, roster, spaCy names, policy keywords
    redactor.py        masks detected values; applies approved fixes
    review.py          the Gemini call, on masked text only
    guardrails.py      hard checks (no raw PII ever leaves the machine)
    pipeline.py        runs the steps in order; never auto-applies a change
  app.py               the local web page (Gradio)
  coppa_agent/         the ADK agent (root_agent): local mask step -> Gemini review step
  scripts/             helper scripts (e.g. a live model smoke test)
  tests/               the spec's scenarios, written as tests
```

## Setup

```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm
export GEMINI_API_KEY=your_key_here      # from Google AI Studio
```

Copy `roster.example.txt` to `roster.local.txt` and put your real class names there. That file
is git-ignored and never sent anywhere.

## Run the app

From the project root, with your key set:

```
python app.py
```

Open the local URL it prints. Paste text or upload a file, click Screen, tick the privacy
findings you want to mask, and click Apply selected to get your cleaned copy and a report.

## Run the agent (ADK)

The same engine is also wrapped as a Google ADK agent. It runs as two steps in sequence so the
privacy boundary is structural: a custom, non-LLM step masks the text on your machine and writes
the result to shared state, then a Gemini review step reads only the masked text. A before-model
callback blocks the call if any raw value is ever present.

```
pip install google-adk
adk web        # opens a dev UI; pick the coppa_screener agent
# or
adk run coppa_agent
```

## Build status

Built in phases. Done: spec; scaffold; config + the privacy-boundary guardrail; the local
detector (regex, roster, spaCy, policy keywords) with tests; the Gemini review step on masked
text with structured output; the pipeline with graceful degradation; the approval gate; the
Gradio web page; and the ADK agent (a sequential local-mask + Gemini-review agent with a
before-model security callback). 31 tests pass (2 more run once a key and the spaCy model are
present).

Course concepts demonstrated: security features (the boundary guardrail), an ADK agent
(coppa_agent), and deployability — three of the required minimum, plus the Agents CLI via
`adk run` / `adk web`.

Next: the capstone writeup, a cover/architecture image, the 5-minute video, and pushing the
public repo.
