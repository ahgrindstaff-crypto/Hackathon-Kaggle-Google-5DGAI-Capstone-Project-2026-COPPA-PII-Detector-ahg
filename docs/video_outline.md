# 5-minute video outline

Target: under 5:00. Upload to YouTube (public or unlisted-public). Record at 1080p. Use only
fabricated text on camera — never real student data. The beats below give timings, what to show,
and talking points in plain language; say them your way.

---

### 0:00 – 0:30 · The problem (talk to camera or over a slide)

On screen: you, or a title card with the project name.

Say, roughly: "I teach middle school computer science. Over a year I make and share a lot of
text — worksheets, slides, code, announcements. Every so often something slips in that shouldn't
go out: a student's name, an ID, an email, a worksheet that tells kids to sign up somewhere with
their full name. Some of my students are under 13, so that's a COPPA problem, and FERPA covers
student records regardless. I built an agent that catches those before they leave my hands."

### 0:30 – 1:00 · Why it's hard — the paradox

On screen: a simple title — "A tool that screens for student data can't send it to a model."

Say: "Here's the trap. If a screening tool sends the student data to an AI to find it, the tool
becomes the leak. So the whole thing is built around one rule: the identifiers get found and
removed on my machine, and the model only ever sees text that's already masked."

### 1:00 – 1:30 · Why an agent

On screen: keep the title, or cut to the diagram fading in.

Say: "A good pass has two different jobs. Finding emails and ID numbers is a job for plain
pattern-matching — fast, exact, and safe to run locally. Judging whether a sentence makes a
student identifiable without naming them is a job for a model. An agent lets me sequence those
and put a hard wall between them, so the safe step always runs first."

### 1:30 – 2:30 · Architecture (diagram on screen the whole time)

On screen: docs/architecture.png, full frame. Point to each part as you say it.

Say: "It's a Google ADK sequential agent. Step one is a custom agent with no model — it runs the
detector and masker locally and writes only the masked text into shared state. Then comes the
privacy boundary: only masked text crosses it. Step two is a Gemini agent that reads just the
masked text and flags the gray areas. And there's a guardrail wired into ADK's before-model
callback that checks the outgoing request one last time and blocks the call if any raw value is
present. After that, findings are labeled privacy or policy, and I approve each one — nothing
changes on its own."

### 2:30 – 4:00 · Demo (screen recording — this is the heart of the video)

On screen: the Gradio page (`python app.py`).

1. Paste a short fabricated note that includes a fake name, an 8-digit ID, an email, a phone, a
   "join our class Discord" line, and a "sign up with your full name" line.
2. Click Screen. Show the privacy findings as checkboxes and the policy findings in their own
   list. Say: "Privacy items I can mask; policy items it flags for me to revise — it won't
   rewrite a lesson on its own."
3. Tick the privacy items, click Apply. Show the cleaned copy with placeholders and the report.
   Say: "The report lists what was found and masked — and notice there are no raw values in it."
4. Quick cut to a terminal: run `python -m pytest -q`, show 31 passing. Say: "One of these tests
   blocks all network access and proves detection still works — that's the privacy promise as a
   test, not a claim." (Optional: `adk web` for two seconds to show the agent runs.)

### 4:00 – 4:40 · The build + course concepts

On screen: back to you, or a short bullet card.

Say: "It's plain Python — the data-touching part is standard library plus spaCy, so it runs
offline. The model layer uses the Gemini SDK; the agent layer uses ADK; there's a Gradio page
for daily use. I built it spec-first, and the spec's scenarios are the test suite. For the course
concepts: security features in the boundary and the guardrail, an ADK agent in the sequential
design, and deployability through the Gradio app and the Agents CLI."

### 4:40 – 5:00 · Value and close

Say: "The privacy rules are federal, but the policy rules live in a config file, so a colleague
in another district can adapt it without touching the core. It never decides for me — it surfaces
and explains, and I keep the judgment. That's the point: make the easy mistakes harder to make,
and keep a teacher in the loop."

---

## Repo checklist (the public Project Link)

- Create a public GitHub repo and push the project.
- Confirm `.gitignore` excludes `roster.local.txt`, `.env`, and `requirements.lock.txt` (it does).
- Do NOT commit any API key or a real roster. `roster.example.txt` (fake names) is fine.
- The README already covers problem, solution, architecture (with the diagram), and setup.
- Put the repo URL in the writeup as the Project Link.
- Quick self-test before sharing: clone into a fresh folder, follow the README setup, run
  `python -m pytest -q`, and confirm the app launches with `python app.py`.
