# COPPA / PII Screener

### An agent that helps teachers catch student data before it gets shared — without ever sending that data to a model

**Track: Agents for Good (advancing education)**

---

## The problem

I teach middle school computer science. Over a school year I produce and collect a steady stream of text: worksheets, slide notes, lesson docs, code samples, announcements, examples I paste into other tools. A lot of it gets posted to a class site, pushed to GitHub Pages, or shared with colleagues. And every so often, something in that text shouldn't go out the door — a student's name in an example, an email in a screenshot caption, an ID number left in a spreadsheet, a worksheet that tells kids to sign up somewhere with their full name.

That's a real compliance surface. Some of my students are under 13, which puts COPPA in play, and student records are covered by FERPA regardless of age. The rules are not vague about what counts as a student identifier. The hard part isn't knowing the rules — it's noticing, in the moment, across hundreds of documents, that a particular line crosses one.

So I wanted a tool that screens whatever I'm about to share and flags the privacy and policy problems before they leave my hands.

There's a catch that defines the whole project: **a tool that screens for student data cannot send that student data to an AI model in order to find it.** If it does, the tool becomes the leak it was supposed to prevent. That single constraint shaped every design decision that follows.

## Why an agent

This isn't a one-shot prompt. A good screening pass has distinct jobs that need different tools: deterministic detection of things like emails and ID numbers, where a regular expression is exactly right and an LLM is overkill and unsafe; and judgment about things a pattern can't catch — a student who's identifiable from context without being named, a sentence that quietly points kids toward a chat platform they're not allowed to use. The second job is where a model earns its place.

An agent lets me sequence those jobs and put a hard boundary between them. The deterministic work runs first, locally; the model only ever sees what's left after the identifiers are stripped out. That ordering is the safety property, and an agent framework is what makes the ordering structural instead of something I have to remember to do.

## Architecture

![architecture](architecture.png)

The system runs as a **Google ADK `SequentialAgent`** with two steps and a boundary between them.

**Step 1 — local mask agent (no model).** This is a custom ADK agent with no LLM attached. It runs a deterministic detector over the raw text on my machine: regular expressions for emails, phone numbers, SSN-style numbers, dates, our district's 8-digit student IDs, addresses, and handles; an exact match against a local class roster for student names; and spaCy named-entity recognition to catch names the roster misses. It also does a keyword first pass for our district's policy rules. It then masks every identifier it found, replacing each with a typed placeholder like `[[STUDENT_NAME]]`, and writes the masked text — and only the masked text — into shared state. Because this step has no model, the raw document cannot reach one here.

**The privacy boundary.** Only masked text crosses it. The raw values never do.

**Step 2 — Gemini review agent.** This is an ADK `LlmAgent` backed by `gemini-2.5-flash`. Its instructions read only the masked text from shared state. It looks for the things patterns can't: quasi-identifiers (a student described uniquely without a name), sensitive context (IEP/504, medical, disciplinary, family circumstances), and the quieter policy cases like "post your answer in the class channel." It returns its findings as structured JSON.

**The guardrail.** The review agent has a `before_model_callback` — ADK's own hook that runs immediately before the model is called. It re-checks the outgoing request against the list of raw values the masker removed, and if any one of them is present, it blocks the call. This is belt-and-suspenders: after the sequential design, it should never fire. That's the point. The boundary is enforced by code at the last possible moment, not by trusting the model to behave.

After review, the local and model findings are combined and labeled **privacy** (from COPPA/FERPA) or **policy** (from district board policy). Nothing is changed automatically. I review every finding and approve, edit, or skip each one. Only then is a cleaned copy produced, along with a report that lists what was found and what was masked — and the report contains placeholders only, never raw values.

## The build

The core is plain Python. The detector depends only on the standard library and spaCy, so the part that touches student data is light and runs offline. The model layer uses the `google-genai` SDK; the agent layer uses `google-adk`. There's a Gradio web page for everyday use — paste or upload text, tick the privacy findings to mask, get a cleaned copy and a report — and the same engine runs as the ADK agent for `adk web` / `adk run`.

I built it spec-first. Before writing code I wrote a specification defining what counts as PII, what the policy rules are, what the tool must never do, and a set of Given/When/Then scenarios. Those scenarios became the test suite. There are 31 passing tests. The one I care about most blocks all network access and confirms detection still works — that's the proof, not the promise, that student data never leaves the machine during detection. Another monkeypatches the model call to explode if it's ever reached, then feeds in text with a raw email, and confirms the guardrail stops the run instead of leaking. A third confirms the approval gate: with nothing approved, the output is unchanged.

The tool also degrades gracefully. If there's no API key or the network is down, the local detection still runs and the model step is skipped with a plain notice. The only thing it refuses to downgrade is a leak — that always stops the run.

### Course concepts demonstrated

- **Security features** — the privacy boundary, the local-first detection, the no-network test, and the ADK `before_model_callback` that blocks a leaking request.
- **Agent / multi-agent system (ADK)** — a `SequentialAgent` composing a custom non-LLM agent with a Gemini `LlmAgent`, sharing state.
- **Deployability** — runs locally as a Gradio app and as an ADK agent via the Agents CLI (`adk web` / `adk run`), with setup documented in the README.

## Value, and who it's for

This is built for teachers, by a teacher. The immediate user is me, but it's written to be shared. The privacy rules are federal and the same everywhere; the policy rules live in a config file, so a colleague in another district can adjust "no student forums" or "no full-name sign-ups" to match their own board policy without touching the screening core. The part that touches student data installs nothing extra and needs no internet, which matters in a locked-down district network.

The deeper value is the stance. The tool never decides for you. It surfaces, labels, and explains; you keep the judgment. A teacher should understand the legal risk, not outsource it to a model — so the design keeps a human in the loop by construction and keeps the most sensitive data off the wire entirely.

## Limitations

I want to be honest about the edges. This is a screening aid, not legal advice and not a compliance certificate. The regular expressions are good but imperfect — addresses and ZIP-like numbers especially will sometimes over- or under-flag, which is exactly why every finding goes to a human rather than being applied automatically. The model review is a second net, not a guarantee. And it's text-only for now; images and audio are out of scope. None of this replaces district policy or a data protection officer; it makes the easy mistakes harder to make.

## Running it

The public repository includes a README with setup steps. In short: install the requirements, download the spaCy English model, set `GEMINI_API_KEY` from Google AI Studio, copy your class roster to a local file the tool reads on its own (it never passes through the web page), and run either `python app.py` for the web page or `adk web` for the agent. No keys or student data are in the repository.
