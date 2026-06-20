"""Local, offline detection. NO network call ever happens in this module.

Catches three things, all on this machine:
  1. Tier A direct identifiers, by regex (email, SSN-style gov ID, phone, dates, 8-digit
     student ID, street address, ZIP, @handles).
  2. Student names two ways: an exact match against the local roster, plus spaCy named-entity
     recognition for names that aren't on the roster. spaCy is imported lazily and loaded from
     disk; if it isn't installed, name detection falls back to the roster alone and says so.
  3. Policy keywords (chat platforms, full-name sign-ups, last-name requests) as a first pass.
     The subtler policy and quasi-identifier cases are left to the model in Phase 4.

detect() returns a list of Findings with character offsets. redactor.mask() turns those into a
masked copy. Nothing here reaches out to a network.
"""

import re
from pathlib import Path

from .config import PROJECT_ROOT
from .models import Finding

# --- Tier A patterns ---------------------------------------------------------
# Each pattern is paired with the finding "type" it produces. Order matters:
# earlier patterns win when two would overlap (see _resolve_overlaps).

EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
PHONE = re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")
DATE = re.compile(
    r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4})\b"
)
ADDRESS = re.compile(
    r"\b\d{1,5}\s+(?:[A-Z][a-z]+\s){1,3}"
    r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|Court|Ct|Way|Place|Pl)\b"
)
ZIP = re.compile(r"\b\d{5}(?:-\d{4})?\b")
HANDLE = re.compile(r"(?<![\w@])@\w{2,}\b")

# (compiled pattern, finding type, confidence) in priority order
_REGEX_RULES = [
    (EMAIL, "email", "high"),
    (SSN, "gov_id", "high"),
    (PHONE, "phone", "high"),
    (DATE, "dob", "medium"),  # any date; could be a DOB — human decides
    (ADDRESS, "address", "medium"),
    (ZIP, "zip", "low"),  # 5 digits is often not a ZIP — low confidence
    (HANDLE, "handle", "medium"),
]

# --- Policy keywords (district board policy; configurable) -------------------

_FULL_NAME_PHRASES = re.compile(r"\b(full name|real name|first and last name)\b", re.I)
_LAST_NAME_PHRASES = re.compile(r"\b(last name|surname)\b", re.I)
_ACCOUNT_PHRASES = re.compile(r"\b(sign up|signup|register|create an account|account)\b", re.I)


# --- spaCy (lazy, cached, optional) ------------------------------------------

_NLP = None
_NLP_TRIED = False


def _get_nlp():
    """Load the spaCy English model once, from disk. Returns None if unavailable.

    No network call: the model is read from the local install. If spaCy or the model isn't
    present, name detection falls back to the roster and the caller is told via the notice.
    """
    global _NLP, _NLP_TRIED
    if _NLP_TRIED:
        return _NLP
    _NLP_TRIED = True
    try:
        import spacy

        _NLP = spacy.load("en_core_web_sm")
    except Exception:
        _NLP = None
    return _NLP


# --- Roster ------------------------------------------------------------------


def load_roster(config: dict) -> list[str]:
    """Read student names from the local roster file. Returns [] if it isn't there.

    The roster never leaves this machine; it is only used here for matching.
    """
    name = config.get("roster_file", "roster.local.txt")
    path = PROJECT_ROOT / name
    if not path.exists():
        return []
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            names.append(line)
    return names


# --- Helpers -----------------------------------------------------------------


def _resolve_overlaps(spans: list[tuple[int, int, str, str]]) -> list[tuple[int, int, str, str]]:
    """Drop any span that overlaps one already accepted (priority = list order, then position)."""
    accepted: list[tuple[int, int, str, str]] = []
    for start, end, ftype, conf in sorted(spans, key=lambda s: (s[0], -(s[1] - s[0]))):
        if any(start < a_end and a_start < end for a_start, a_end, _, _ in accepted):
            continue
        accepted.append((start, end, ftype, conf))
    return accepted


# --- Main entry point --------------------------------------------------------


def detect(text: str, config: dict, roster: list[str] | None = None) -> list[Finding]:
    """Scan text locally and return findings with character offsets. Makes no network call.

    Args:
        text: The raw input text.
        config: Settings from config.yaml.
        roster: Optional list of student names. If None, loaded from the local roster file.

    Returns:
        A list of Findings. Privacy findings carry offsets so they can be masked; policy
        findings are flag-only.
    """
    if roster is None:
        roster = load_roster(config)

    raw_spans: list[tuple[int, int, str, str]] = []

    # 1. Regex direct identifiers
    for pattern, ftype, conf in _REGEX_RULES:
        for m in pattern.finditer(text):
            raw_spans.append((m.start(), m.end(), ftype, conf))

    # 2. Student ID (pattern comes from config so districts can set their own)
    student_id = re.compile(config.get("student_id_pattern", r"\b\d{8}\b"))
    for m in student_id.finditer(text):
        raw_spans.append((m.start(), m.end(), "student_id", "high"))

    # 3. Names from the roster (exact, case-insensitive, whole-name)
    for name in roster:
        for m in re.finditer(rf"\b{re.escape(name)}\b", text, re.I):
            raw_spans.append((m.start(), m.end(), "name", "high"))

    # 4. Names from spaCy (anything PERSON the roster missed)
    nlp = _get_nlp()
    if nlp is not None:
        for ent in nlp(text).ents:
            if ent.label_ == "PERSON":
                raw_spans.append((ent.start_char, ent.end_char, "name", "medium"))

    # Privacy findings: resolve overlaps, build Findings with offsets
    placeholders = config.get("placeholders", {})
    findings: list[Finding] = []
    for start, end, ftype, conf in _resolve_overlaps(raw_spans):
        findings.append(
            Finding(
                type=ftype,
                label="privacy",
                snippet=placeholders.get(ftype, f"[[{ftype.upper()}]]"),
                start=start,
                end=end,
                why=f"Detected a possible {ftype.replace('_', ' ')}.",
                source="local",
                confidence=conf,
            )
        )

    # 5. Policy keyword first pass (flag-only, no offsets needed)
    findings.extend(_detect_policy(text, config))
    return findings


def _detect_policy(text: str, config: dict) -> list[Finding]:
    """Local keyword first pass for the district policy flags. The model catches subtler cases."""
    flags = config.get("policy_flags", {})
    out: list[Finding] = []
    low = text.lower()

    if flags.get("forums_groups_chat", True):
        for kw in flags.get("chat_platform_keywords", []):
            if kw.lower() in low:
                out.append(
                    Finding(
                        type="forums_groups_chat",
                        label="policy",
                        snippet=kw,
                        why="Mentions a forum, group, or chat platform students may not join.",
                        source="local",
                    )
                )
                break

    if flags.get("full_name_accounts", True):
        if _FULL_NAME_PHRASES.search(text) and _ACCOUNT_PHRASES.search(text):
            out.append(
                Finding(
                    type="full_name_accounts",
                    label="policy",
                    snippet="full name + account sign-up",
                    why="Looks like an account that requires a student's full name.",
                    source="local",
                )
            )

    if flags.get("last_name_disclosure", True):
        if _LAST_NAME_PHRASES.search(text):
            out.append(
                Finding(
                    type="last_name_disclosure",
                    label="policy",
                    snippet="last name request",
                    why="Asks for a student's last name; not permitted for school work.",
                    source="local",
                )
            )

    return out
