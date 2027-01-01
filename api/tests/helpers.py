"""
helpers.py  --  shared bits for the tests.

The tests never contact assist.org. They use the files in tests/fixtures/,
which are exact copies of what ASSIST sent on the day this tool was written
(Diablo Valley College, 2026-2027).
"""

import json
import os
import sys
from pathlib import Path

# Existing tests expect the local file cache. Shared-cache tests set the
# database URL themselves.
os.environ.pop("CACHE_DATABASE_URL", None)
os.environ.pop("SUPABASE_DATABASE_URL", None)
os.environ.pop("CACHE_BACKEND", None)

# Let the tests import the program's files from the folder above this one.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agreement_parser import Agreement, Requirement, Row, Section, parse_agreement  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load(name):
    """Read one fixture file."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def real_agreement(name):
    """Parse one of the saved real agreements, e.g. real_agreement('dvc_to_ucb_eecs')."""
    saved = load(f"{name}.json")
    return parse_agreement(saved["result"], saved["key"])


def by_label(agreement):
    """{'MATH 51': Requirement, ...} for easy lookups in tests."""
    return {requirement.label: requirement for requirement in agreement.requirements}


# ----------------------------------------------------------------------
# Tiny made-up agreements, for testing the merge rules one at a time
# ----------------------------------------------------------------------

def need(label, options, level="required", kind="course", review_reason=""):
    """
    A made-up requirement. `options` uses the same shape as the real thing:
        [["A"]]            take A
        [["A", "B"]]       take A AND B
        [["A"], ["B"]]     take A OR B
        []                 not offered
    """
    text = " OR ".join(" AND ".join(option) for option in options) or "No Course Articulated"
    row = Row(receiving=label, receiving_kind="course", receiving_courses=[],
              sending=text, options=options, notes=[])
    return Requirement(
        kind=kind, level=level, level_reason="", heading="TEST", label=label,
        instruction="Complete 1 course from the following" if kind != "course" else "",
        options=options, sections=[Section("A", "", "", [], [row])], notes=[],
        review_reason=review_reason,
    )


def school(code, requirements, major="Test Major"):
    """A made-up agreement for the university with short code `code`."""
    return Agreement(
        school=f"University of {code}", school_code=code, school_id=1,
        college="Test College", college_id=2, major=major, year="2026-2027",
        key="", url="", requirements=list(requirements),
    )
