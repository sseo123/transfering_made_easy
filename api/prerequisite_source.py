"""
prerequisite_source.py  --  what must be taken before each course.

PrerequisiteSource is the swap point. ASSIST does not list prerequisites, so
they will come from a college's own catalog. That data is not collected yet,
and the only version here knows no rules.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PrerequisiteRule:
    """One rule a college's catalog states about one course."""

    course: str           # as course_codes.course_code() writes it
    kind: str             # "prerequisite", "corequisite" or "advisory"
    options: list         # same shape as an agreement: [["A", "B"], ["C"]] is (A AND B) OR C
    note: str = ""        # wording with no course code, such as "or placement"
    source_url: str = ""  # the catalog page a student can check


class PrerequisiteSource:
    """Look up the rules for some courses at one college."""

    def rules_for(self, college, catalog_year, courses):
        """
        college:       name as ASSIST writes it, "Diablo Valley College"
        catalog_year:  "2026-2027"
        courses:       course codes, ["MATH 193", "PHYS 130"]
        Returns a list of PrerequisiteRule. A course can have several rules.
        A missing course means "not known", not "has no prerequisites".
        """
        raise NotImplementedError


class NoPrerequisites(PrerequisiteSource):
    """Used until a college's prerequisites are collected and reviewed."""

    def rules_for(self, college, catalog_year, courses):
        return []
