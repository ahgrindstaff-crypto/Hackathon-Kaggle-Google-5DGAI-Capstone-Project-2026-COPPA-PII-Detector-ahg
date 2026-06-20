"""Quick check that the Gemini review step works on your machine.

Run from the project root, with your key set:
    export GEMINI_API_KEY=...        # from Google AI Studio
    python scripts/smoke_review.py

It sends a short, ALREADY-MASKED sample to Gemini and prints what comes back. No real student
data is involved.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from src.config import load_config, get_api_key
from src.review import review_masked

# This text is already masked. Note it has no raw identifiers — only a quasi-identifier and a
# quiet policy phrase, which are exactly the things the local layer can't catch.
SAMPLE = (
    "Reminder for [[STUDENT_NAME]]: the new student who just moved here from Japan should sit "
    "with a partner today. Post your finished project in the class channel so everyone can see it."
)


def main() -> None:
    api_key = get_api_key()
    if not api_key:
        print("No GEMINI_API_KEY found. Set it and re-run:  export GEMINI_API_KEY=your_key")
        return

    config = load_config()
    instructions = (pathlib.Path(__file__).resolve().parent.parent / "instructions.md").read_text()

    findings = review_masked(SAMPLE, instructions, config, api_key)
    if not findings:
        print("Model returned no findings.")
        return
    for f in findings:
        print(f"  [{f.label}] {f.type} ({f.confidence}): {f.why}")
        if f.suggested_rewrite:
            print(f"      suggested: {f.suggested_rewrite}")


if __name__ == "__main__":
    main()
