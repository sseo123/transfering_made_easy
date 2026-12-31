import hashlib
import html
import itertools
import json
import re
import urllib.parse
from dataclasses import asdict, dataclass, field

# If a "choose N of these" requirement would produce more combinations than
# this, we stop and mark it for manual review instead.
MAX_COMBINATIONS = 400


# ======================================================================
# The plain facts we produce
# ======================================================================

@dataclass
class Course:
    """One course, at the community college or at the university."""
    code: str            # "MATH 192"
    title: str           # "Analytic Geometry and Calculus I"
    units: str           # "5" or "3-4" ("" if ASSIST does not say)
    subject: str = ""    # ASSIST's name for the prefix, e.g. "Mathematics"


@dataclass
class Row:
    """One line of an agreement: university side <- community college side."""
    receiving: str                # university side, e.g. "MATH 51",
                                  # "BIOLOGY 1A AND BIOLOGY 1AL",
                                  # "Courses that satisfy Reading & Composition A"
    receiving_kind: str           # "course", "series", "requirement" or "area"
    receiving_courses: list       # the university Course(s) in this row
    sending: str                  # community college side as ASSIST shows it,
                                  # e.g. "MATH 194 AND MATH 294" or
                                  # "No Course Articulated"
    options: list                 # see "OPTIONS" at the top of this file
    notes: list                   # all of ASSIST's small-print for this row
    labels: list = field(default_factory=list)
                                  # just the small-print attached to the
                                  # university side, e.g. "Required for
                                  # admission" (used to decide the level)
    review_reason: str = ""       # filled in when we could not interpret it


@dataclass
class Section:
    """A lettered block of rows inside a group."""
    letter: str                   # "A", "B", ...
    header: str                   # sub-heading ASSIST prints above it, if any
    instruction: str              # e.g. "Complete 1 course from the following"
    notes: list
    rows: list
    rule: str = "all"             # "all" rows needed, "choose" some, or "review"
    count: int = 0                # how many to choose when rule == "choose"
    review_reason: str = ""


@dataclass
class Group:
    """A box of sections, with ASSIST's instruction for the box."""
    number: int
    heading: str                  # nearest heading above the group
    titles: list                  # all headings directly above the group
    instruction: str              # e.g. "Complete A, B, and C"
    notes: list
    sections: list
    rule: str = "each_section"    # see _group_rule()
    count: int = 0
    review_reason: str = ""


@dataclass
class Requirement:
    """
    One thing the university asks for, in terms of community college courses.

    kind:
        "course"  one row that must be completed
        "choose"  a pick-from-a-list requirement
        "review"  an instruction we will not guess at; shown as ASSIST words it
    level:
        "required" or "recommended"
    """
    kind: str
    level: str
    level_reason: str             # the ASSIST wording that decided the level
    heading: str
    label: str                    # short name, e.g. "MATH 51"
    instruction: str              # ASSIST's instruction (for choose / review)
    options: list                 # see "OPTIONS" at the top of this file
    sections: list                # the rows, kept so we can show them as ASSIST does
    notes: list
    review_reason: str = ""
    id: str = ""                  # see _assign_ids()

    @property
    def rows(self):
        return [row for section in self.sections for row in section.rows]


@dataclass
class Agreement:
    """One major at one university, for one community college and year."""
    school: str                   # "University of California, Berkeley"
    school_code: str              # "UCB"
    school_id: int
    college: str                  # "Diablo Valley College"
    college_id: int
    major: str
    year: str                     # "2026-2027"
    key: str                      # ASSIST's id for this agreement
    url: str                      # link to the same agreement on assist.org
    groups: list = field(default_factory=list)
    requirements: list = field(default_factory=list)
    courses: dict = field(default_factory=dict)   # college course code -> Course

    def to_dict(self):
        return asdict(self)


# ======================================================================
# Entry point
# ======================================================================

def parse_agreement(result, key=""):
    """
    Turn one raw ASSIST agreement (from AssistClient.get_agreement) into an
    Agreement full of Requirements.
    """
    receiving = _unpack(result.get("receivingInstitution")) or {}
    sending = _unpack(result.get("sendingInstitution")) or {}
    year = _unpack(result.get("academicYear")) or {}

    agreement = Agreement(
        school=_latest_name(receiving),
        school_code=_clean(receiving.get("code")),
        school_id=receiving.get("id") or 0,
        college=_latest_name(sending),
        college_id=sending.get("id") or 0,
        major=_clean(result.get("name")),
        year=_clean(year.get("code")),
        key=key,
        url=_agreement_url(year.get("id"), sending.get("id"), receiving.get("id"), key),
    )

    # The right-hand side of every row, looked up by the row's id.
    articulations = {}
    for entry in _unpack(result.get("articulations")) or []:
        articulations.setdefault(entry.get("templateCellId"), entry)

    # Walk the page top to bottom.
    assets = [
        asset for asset in _unpack(result.get("templateAssets")) or []
        if asset.get("type") in ("RequirementTitle", "RequirementGroup")
    ]
    assets.sort(key=lambda asset: asset.get("position") or 0)

    titles = []               # headings directly above the current group
    last_was_group = False
    for asset in assets:
        if asset["type"] == "RequirementTitle":
            if last_was_group:
                titles = []   # a new heading after a group starts a new block
            titles.append(_clean(asset.get("content")))
            last_was_group = False
            continue

        last_was_group = True
        group = _parse_group(
            asset, len(agreement.groups) + 1, list(titles), articulations,
            agreement.courses,
        )
        agreement.groups.append(group)
        agreement.requirements.extend(_requirements_from_group(group))

    _assign_ids(agreement)
    return agreement


def _assign_ids(agreement):
    """
    Give every requirement an id that stays the same between downloads, so a
    student's saved choice still finds its requirement later.

    It is built only from the university's side of the page (school, major,
    heading, label, rows). The year and the college courses are left out on
    purpose: they can change while the requirement is still the same one.
    """
    seen = {}
    for requirement in agreement.requirements:
        parts = [str(agreement.school_id), agreement.major, requirement.heading, requirement.label]
        parts += [row.receiving for row in requirement.rows]
        digest = hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()[:16]
        seen[digest] = seen.get(digest, 0) + 1
        requirement.id = digest if seen[digest] == 1 else f"{digest}-{seen[digest]}"


# ======================================================================
# Reading the layout: groups, sections, rows
# ======================================================================

def _parse_group(asset, number, titles, articulations, catalog):
    sections = []
    pending_header = ""
    raw_sections = sorted(asset.get("sections") or [], key=lambda s: s.get("position") or 0)
    for raw in raw_sections:
        if raw.get("type") == "SectionHeader":
            pending_header = _clean(raw.get("content"))
            continue
        if raw.get("type") != "Section":
            continue
        rows = []
        for raw_row in sorted(raw.get("rows") or [], key=lambda r: r.get("position") or 0):
            row_notes = _contents(raw_row.get("attributes"))
            for cell in sorted(raw_row.get("cells") or [], key=lambda c: c.get("position") or 0):
                row = _parse_row(cell, articulations.get(cell.get("id")), catalog)
                row.notes = _unique(row_notes + row.notes)
                rows.append(row)
        advisements = sorted(raw.get("advisements") or [], key=lambda a: a.get("position") or 0)
        rule, count, why = _section_rule(advisements, rows)
        sections.append(Section(
            letter=chr(ord("A") + len(sections)),
            header=pending_header,
            instruction=". ".join(filter(None, (_advisement_text(a) for a in advisements))),
            notes=_contents(raw.get("attributes")),
            rows=rows,
            rule=rule,
            count=count,
            review_reason=why,
        ))
        pending_header = ""

    instruction = asset.get("instruction")
    rule, count, why = _group_rule(instruction, sections)
    notes = _contents(asset.get("attributes"))
    for advisement in asset.get("advisements") or []:
        # Rare: an extra instruction attached to the whole group. We show it
        # and do not try to interpret the group ourselves.
        notes.append(_advisement_text(advisement))
        rule, count, why = "review", 0, "the group carries an extra instruction"
    return Group(
        number=number,
        heading=titles[-1] if titles else "",
        titles=titles,
        instruction=_group_instruction_text(
            instruction, len(sections), bool(asset.get("hideSectionLetters")), number
        ),
        notes=notes,
        sections=sections,
        rule=rule,
        count=count,
        review_reason=why,
    )


def _parse_row(cell, entry, catalog):
    """One row: the university side from `cell`, the college side from `entry`."""
    kind = cell.get("type")
    receiving_courses = []
    if kind == "Course":
        course = _course(cell.get("course") or {})
        receiving, receiving_kind, receiving_courses = course.code, "course", [course]
    elif kind == "Series":
        series = cell.get("series") or {}
        members = sorted(series.get("courses") or [], key=lambda c: c.get("position") or 0)
        receiving_courses = [_course(c) for c in members]
        joiner = f" {(series.get('conjunction') or 'And').upper()} "
        receiving = joiner.join(c.code for c in receiving_courses) or _clean(series.get("name"))
        receiving_kind = "series"
    elif kind == "Requirement":
        receiving = _clean((cell.get("requirement") or {}).get("name"))
        receiving_kind = "requirement"
    elif kind == "GeneralEducation":
        receiving = _clean((cell.get("generalEducationArea") or {}).get("name"))
        receiving_kind = "area"
    elif kind == "CSUGE":
        area = cell.get("csuge") or {}
        receiving = _clean(f"CSU GE {area.get('code', '')}: {area.get('name', '')}")
        receiving_kind = "area"
    else:
        receiving, receiving_kind = _clean(f"({kind})"), "requirement"

    notes = []
    for name in ("courseAttributes", "seriesAttributes", "requirementAttributes",
                 "generalEducationAreaAttributes", "attributes"):
        notes += _contents(cell.get(name))
    for crossed in cell.get("visibleCrossListedCourses") or []:
        other = _course(crossed.get("course") or crossed)
        if other.code:
            notes.append(f"{receiving} is the same course as {other.code}")

    articulation = (entry or {}).get("articulation") or {}
    for name in ("courseAttributes", "seriesAttributes", "requirementAttributes", "attributes"):
        notes += _contents(articulation.get(name))
    extra = (entry or {}).get("receivingAttributes")
    if isinstance(extra, dict):
        for name in ("courseAttributes", "seriesAttributes", "attributes"):
            notes += _contents(extra.get(name))

    options, sending, sending_notes, why = _parse_sending(
        articulation.get("sendingArticulation") if entry else None,
        any_of_by_default=(receiving_kind == "area"),
        catalog=catalog,
    )
    return Row(
        receiving=receiving,
        receiving_kind=receiving_kind,
        receiving_courses=receiving_courses,
        sending=sending,
        options=options,
        notes=_unique(notes + sending_notes),
        labels=_unique(notes),
        review_reason=why,
    )


def _parse_sending(sending, any_of_by_default, catalog):
    """
    Read the community college side of a row.

    ASSIST stores it as GROUPS of courses. Inside a group the courses are all
    joined by the same word (AND or OR); between two groups there is a
    separate AND/OR. Example for Berkeley's COMPSCI 61A:

        group 0: COMSC 140                    --+
                                                 OR
        group 1: COMSC 240 AND MATH 192       --+

    Returns (options, text as ASSIST shows it, notes, review_reason).
    """
    if not sending:
        return [], "No Course Articulated", [], ""

    notes = _contents(sending.get("attributes"))
    for denied in sending.get("deniedCourses") or []:
        notes.append(f"Denied course: {_code(denied)}")

    items = sorted(sending.get("items") or [], key=lambda item: item.get("position") or 0)
    groups = [item for item in items if item.get("type") == "CourseGroup"]
    if not groups:
        return [], _clean(sending.get("noArticulationReason")) or "No Course Articulated", notes, ""

    why = ""
    group_options, group_texts, positions = [], [], []
    for group in groups:
        members = sorted(
            (m for m in group.get("items") or [] if m.get("type") == "Course"),
            key=lambda m: m.get("position") or 0,
        )
        codes = []
        for member in members:
            course = _course(member)
            catalog.setdefault(course.code, course)
            codes.append(course.code)
            for content in _contents(member.get("attributes")):
                notes.append(f"{course.code}: {content}")
            for crossed in member.get("visibleCrossListedCourses") or []:
                other = _course(crossed.get("course") or crossed)
                if other.code:
                    notes.append(f"{course.code} is the same course as {other.code}")
        if not codes:
            continue
        joined_with_or = (group.get("courseConjunction") or "And").lower() == "or"
        text = (" OR " if joined_with_or else " AND ").join(codes)
        for content in _contents(group.get("attributes")):
            notes.append(f"{text}: {content}")
        group_options.append([[code] for code in codes] if joined_with_or else [codes])
        group_texts.append(text)
        positions.append(group.get("position") or 0)

    if not group_options:
        return [], "No Course Articulated", notes, ""

    # ASSIST occasionally drops an instruction in between the groups, e.g.
    # "(MATH 182 OR MATH 192) AND [complete 1 course from the following]
    # (BUS 240 OR MATH 193 OR ...)". It is harmless when it just restates
    # "pick one"; anything else we do not interpret.
    for index, item in enumerate(items):
        if item.get("type") == "CourseGroup":
            continue
        advisement = item.get("advisement") or {}
        notes.append(f"ASSIST adds: {_advisement_text(advisement)}")
        following = next(
            (g for g in items[index + 1:] if g.get("type") == "CourseGroup"), None
        )
        restates_pick_one = (
            advisement.get("type") == "NFollowing"
            and advisement.get("amount") == 1
            and following is not None
            and ((following.get("courseConjunction") or "").lower() == "or"
                 or len(following.get("items") or []) == 1)
        )
        if not restates_pick_one:
            why = "ASSIST puts an extra instruction between the course groups"

    # The AND/OR between each pair of neighbouring groups.
    between = {}
    for link in sending.get("courseGroupConjunctions") or []:
        pair = (link.get("sendingCourseGroupBeginPosition"), link.get("sendingCourseGroupEndPosition"))
        between[pair] = (link.get("groupConjunction") or "").lower()
    joins = [between.get(pair) for pair in zip(positions, positions[1:])]

    if any(join not in ("and", "or") for join in joins):
        if any_of_by_default and not any(joins):
            # General-education areas are plain lists: any one course counts.
            joins = ["or"] * len(joins)
        else:
            why = why or "ASSIST lists several course groups without saying AND or OR"
    elif len(set(joins)) > 1:
        why = why or "ASSIST mixes AND and OR between course groups"

    # Build the text the way ASSIST shows it. A group of several courses gets
    # brackets when it sits next to other groups: "COMSC 140 OR (COMSC 240 AND MATH 192)".
    parts = []
    for text, options in zip(group_texts, group_options):
        several_courses = len(options) > 1 or len(options[0]) > 1
        parts.append(f"({text})" if several_courses and len(group_texts) > 1 else text)
    sending_text = parts[0]
    for join, part in zip(joins, parts[1:]):
        sending_text += f" {join.upper()} {part}" if join in ("and", "or") else f" , {part}"

    if why:
        return [], sending_text, notes, why

    if not joins or set(joins) == {"or"}:
        combined = [option for options in group_options for option in options]
    else:  # every join is AND
        try:
            combined = _all_of(group_options)
        except _TooMany:
            return [], sending_text, notes, "too many course combinations to list"
    return _tidy(combined), sending_text, notes, ""


# ======================================================================
# Reading the instructions
# ======================================================================
# The wording below copies what the assist.org page itself prints for each
# instruction type, so our output reads the same as the website.

_UNIT_WORDS = {
    "Course": "course", "Unit": "unit", "Series": "series", "Sequence": "sequence",
    "Semester": "semester", "SemesterUnit": "semester unit", "Quarter": "quarter",
    "QuarterUnit": "quarter unit", "CourseOrCombination": "course or combination",
    "Row": "row", "OrMoreCourses": "or more courses", "OrMoreUnits": "or more units",
    "Trimester": "trimester", "TrimesterUnit": "trimester unit",
}
_UNITS_THAT_TAKE_S = set(_UNIT_WORDS) - {"Series", "OrMoreCourses", "OrMoreUnits"}
_UNITS_WITH_DECIMALS = {"Unit", "SemesterUnit", "QuarterUnit", "OrMoreUnits", "TrimesterUnit"}
_QUANTIFIERS = {"UpTo": "up to", "AtLeast": "at least"}
_DETERMINERS = {"Any": "any", "Each": "each", "UpTo": "up to", "AtLeast": "at least"}



def _amount_text(amount, unit):
    """(2, "Course") -> "2 courses";  (8, "Unit") -> "8.00 units"."""
    if amount is None:
        return ""
    number = f"{amount:.2f}" if unit in _UNITS_WITH_DECIMALS else f"{amount:.0f}"
    word = _UNIT_WORDS.get(unit, _clean(unit).lower())
    if unit in _UNITS_THAT_TAKE_S and amount > 1:
        word += "s"
        if unit == "CourseOrCombination":
            word = word.replace("course", "courses")
    return f"{number} {word}"


def _group_instruction_text(instruction, section_count, hide_letters, group_number):
    """The sentence ASSIST prints at the top of a group."""
    if not instruction:
        return ""
    select = instruction.get("selectionType") or "Complete"
    kind = instruction.get("type")
    joiner = (instruction.get("conjunction") or "").lower()

    def letters():
        if section_count == 0 or hide_letters:
            return f"{'every' if joiner == 'and' else 'any'} row in group {group_number}"
        names = [chr(ord("A") + i) for i in range(section_count)]
        if len(names) == 1:
            return "A"
        if len(names) == 2:
            return f"A {joiner} B"
        return ", ".join(names[:-1]) + f", {joiner} {names[-1]}"

    quantifier = _QUANTIFIERS.get(instruction.get("amountQuantifier"), "")
    amount = _amount_text(instruction.get("amount"), instruction.get("amountUnitType"))
    if kind == "Following":
        text = f"{select} the following"
    elif kind == "Conjunction":
        text = f"{select} {letters()}"
    elif kind == "NFromConjunction":
        text = f"{select} {quantifier} {amount} from {letters()}"
    elif kind == "NToNFromConjunction":
        low = _amount_text(instruction.get("fromAmount"), None).split(" ")[0]
        high = _amount_text(instruction.get("toAmount"), instruction.get("unitType"))
        text = f"{select} {low} - {high} from {letters()}"
    elif kind == "NFromArea":
        determiner = instruction.get("toAmountDeterminer")
        to_amount = instruction.get("toAmount") or 0
        area = instruction.get("areaType")
        text = f"{select} {quantifier} {amount} from {_DETERMINERS.get(determiner, '')} "
        text += f"{to_amount:.0f}" if to_amount >= 1 else ""
        text += " of" if determiner in ("Any", "Each") or to_amount >= 1 else ""
        text += " the following " + ("" if area in (None, "None") else area.lower())
    elif kind == "NOrUnits":
        other = _amount_text(instruction.get("toAmount"), instruction.get("toAmountUnitType"))
        text = f"{select} {amount} or {other}"
    elif kind == "NFromFollowing":
        text = f"{select} {instruction.get('amount')} from the following"
    else:
        text = f"{select} ({kind})"
    return _clean(text)


def _advisement_text(advisement):
    """The sentence ASSIST prints at the top of a section."""
    select = advisement.get("selectionType") or "Complete"
    kind = advisement.get("type")
    unit = advisement.get("amountUnitType") or advisement.get("unitType")
    amount = _amount_text(advisement.get("amount"), unit)
    area = advisement.get("areaType")
    area = "" if area in (None, "None") else area.lower()
    if kind == "NFollowing":
        text = f"{select} {amount} from the following"
    elif kind == "CompleteFollowing":
        text = f"{select} the following"
    elif kind == "CompleteAllCourses":
        text = "Complete all courses from this section"
    elif kind == "NFromUnits":
        quantifier = _QUANTIFIERS.get(advisement.get("amountQuantifier"), "")
        text = f"{select} {quantifier} {amount} from this section"
    elif kind == "NToNFollowing":
        low = _amount_text(advisement.get("fromAmount"), None).split(" ")[0]
        text = f"{select} {low} - {_amount_text(advisement.get('toAmount'), unit)} from the following"
    elif kind == "NInNDifferentAreas":
        text = f"{select} {amount} in {advisement.get('areaAmount')} different {area}"
    elif kind == "NInAnyNAreas":
        text = f"{select} {amount} from any {advisement.get('areaAmount')} of the following {area}"
    elif kind == "AdditionalNToReach":
        text = f"{select} additional units to reach {_amount_text(advisement.get('amount'), 'Unit')} total"
    else:
        text = f"{select} ({kind})"
    return _clean(text)


def _countable(instruction, rows):
    """
    Can "N somethings from this list" be counted as "N ROWS of this list"?
    Returns (N, "") if yes, or (0, reason) meaning "we will not interpret this".

    It depends on what is being counted:
      courses    yes: each row is one choice.
      units      no:  "Complete 8 units" depends on which courses you pick.
      series /   only when every row IS a series (several university courses
      sequences  shown together on one line). Otherwise a "sequence" spans
                 several rows (MATH 16A + MATH 16B) and ASSIST does not say
                 which rows belong together, so we do not guess.
      course or  only when the list shows its combinations as single rows.
      combination
    """
    amount = instruction.get("amount")
    unit = instruction.get("amountUnitType") or instruction.get("unitType")
    quantifier = instruction.get("amountQuantifier") or "None"
    word = _UNIT_WORDS.get(unit, str(unit).lower())
    series_rows = [row for row in rows if row.receiving_kind == "series"]

    if quantifier not in ("None", "AtLeast"):
        return 0, "the instruction says 'up to'"
    if unit in ("Course", "Row"):
        pass
    elif unit in ("Series", "Sequence"):
        if not rows or len(series_rows) != len(rows):
            return 0, f"ASSIST counts a '{word}' here without saying which rows make one up"
    elif unit == "CourseOrCombination":
        if not series_rows:
            return 0, "ASSIST counts a 'combination' here without saying which rows make one up"
    else:
        return 0, f"the instruction counts {word}s rather than courses"
    if not isinstance(amount, (int, float)) or amount < 1 or amount != int(amount):
        return 0, "the instruction does not give a whole number of courses"
    return int(amount), ""


def _section_rule(advisements, rows):
    """
    What a section's own instruction means.
    Returns (rule, count, review_reason):
        ("all", 0, "")        every row in the section is needed
        ("choose", N, "")     pick N rows
        ("review", 0, why)    not interpreted
    """
    if not advisements:
        return "all", 0, ""
    if len(advisements) > 1:
        return "review", 0, "the section has more than one instruction"
    advisement = advisements[0]
    kind = advisement.get("type")
    if kind in ("CompleteFollowing", "CompleteAllCourses"):
        return "all", 0, ""
    if kind in ("NFollowing", "NFromUnits"):
        count, why = _countable(advisement, rows)
        if count:
            return "choose", count, ""
        return "review", 0, why
    return "review", 0, f"unfamiliar instruction ({kind})"


def _group_rule(instruction, sections):
    """
    What a group's instruction means.
    Returns (rule, count, review_reason) where rule is one of:

        "each_section"   every section applies ("Complete A, B, and C",
                         "Complete the following", or no instruction at all)
        "one_section"    complete just one section ("Complete A or B")
        "n_from_each"    pick N rows from every section
                         ("Complete 1 course from A and B")
        "n_from_all"     pick N rows from all the rows pooled together
                         ("Complete 1 course from the following")
        "review"         not interpreted
    """
    if not instruction:
        return "each_section", 0, ""
    kind = instruction.get("type")
    joiner = (instruction.get("conjunction") or "").lower()

    if kind == "Following" or (kind == "Conjunction" and joiner == "and"):
        return "each_section", 0, ""
    if kind == "Conjunction" and joiner == "or":
        return "one_section", 0, ""

    if kind in ("NFromConjunction", "NFromArea"):
        rows = [row for section in sections for row in section.rows]
        count, why = _countable(instruction, rows)
        if not count:
            return "review", 0, why
        # The group is already telling us how many to pick, so a section that
        # also gives its own (different) counting instruction is a conflict.
        for section in sections:
            agrees = section.rule == "choose" and section.count == count
            if section.rule != "all" and not agrees:
                return "review", 0, "the group and a section give different counting instructions"
        if kind == "NFromArea":
            plain = (instruction.get("toAmountDeterminer") in (None, "None")
                     and instruction.get("areaType") in (None, "None"))
            if not plain:
                return "review", 0, "the instruction refers to areas"
            return "n_from_all", count, ""
        if joiner == "and" or len(sections) <= 1:
            return "n_from_each", count, ""
        if joiner == "or" and count == 1:
            return "n_from_all", 1, ""
        return "review", 0, "'N courses from A or B' can be read two ways"

    return "review", 0, f"unfamiliar instruction ({kind})"


# ======================================================================
# Turning groups into requirements
# ======================================================================

def _requirements_from_group(group):
    """Apply the group's rule and produce its list of Requirements."""
    sections = [section for section in group.sections if section.rows]
    if not sections:
        return []

    if group.rule == "review":
        return [_review(group, sections, group.review_reason, group.instruction)]

    if group.rule == "each_section":
        requirements = []
        for section in sections:
            if section.rule == "review":
                requirements.append(_review(group, [section], section.review_reason, section.instruction))
            elif section.rule == "choose":
                requirements += _choose_rows(group, [section], section.count, section.instruction)
            else:
                requirements += [_single(group, section, row) for row in section.rows]
        return requirements

    if group.rule == "n_from_each":
        requirements = []
        for section in sections:
            requirements += _choose_rows(group, [section], group.count, group.instruction)
        return requirements

    if group.rule == "n_from_all":
        return _choose_rows(group, sections, group.count, group.instruction)

    # "one_section": complete A or B. Each section is one way to do it.
    if any(section.rule == "review" for section in sections) or any(
        row.review_reason for section in sections for row in section.rows
    ):
        return [_review(group, sections, "one of the sections could not be interpreted", group.instruction)]
    if len(sections) == 1:
        only = sections[0]
        if only.rule == "choose":
            return _choose_rows(group, [only], only.count, only.instruction or group.instruction)
        return [_single(group, only, row) for row in only.rows]
    try:
        options = []
        for section in sections:
            row_options = [row.options for row in section.rows]
            if section.rule == "choose":
                options += _n_of(row_options, section.count)
            else:
                options += _all_of(row_options)
    except _TooMany:
        return [_review(group, sections, "too many course combinations to list", group.instruction)]
    return [_make(group, sections, "choose", group.instruction or "Choose one section", options)]


def _choose_rows(group, sections, count, instruction):
    """'Pick `count` of these rows.'"""
    rows = [row for section in sections for row in section.rows]
    if count >= len(rows):
        # "Complete 1 course from A" where A has a single row: just required.
        return [_single(group, section, row) for section in sections for row in section.rows]
    if any(row.review_reason for row in rows):
        return [_review(group, sections, "one of the rows could not be interpreted", instruction)]
    try:
        options = _n_of([row.options for row in rows], count)
    except _TooMany:
        return [_review(group, sections, "too many course combinations to list", instruction)]
    return [_make(group, sections, "choose", instruction, options)]


def _single(group, section, row):
    """One row that simply has to be completed."""
    only = Section(section.letter, section.header, "", section.notes, [row])
    if row.review_reason:
        return _review(group, [only], row.review_reason, "")
    return _make(group, [only], "course", "", row.options, label=row.receiving)


def _review(group, sections, why, instruction):
    return _make(group, sections, "review", instruction, [], review_reason=why)


def _make(group, sections, kind, instruction, options, label="", review_reason=""):
    rows = [row for section in sections for row in section.rows]
    level, reason = _level(group, sections, rows)
    notes = list(group.notes)
    for section in sections:
        notes += section.notes
    return Requirement(
        kind=kind,
        level=level,
        level_reason=reason,
        heading=group.heading,
        label=label or instruction or "Choose",
        instruction=instruction,
        options=_tidy(options),
        sections=sections,
        notes=_unique(notes),
        review_reason=review_reason,
    )


# ======================================================================
# Required or recommended?
# ======================================================================

def _signal(text):
    """
    Does this piece of ASSIST wording say "required" or "recommended"?
    Returns "required", "recommended", or None when it says neither.
    """
    lowered = (text or "").lower()
    if "not recommended" in lowered:
        return None
    if "recommend" in lowered:
        return "recommended"      # "STRONGLY RECOMMENDED COURSES", "Highly recommended"...
    if "not required" in lowered:
        return "recommended"      # "Course not required for major": optional
    # "Required for admission", "REQUIRED COURSES FOR ADMISSION", "...COURSES
    # REQUIRED FOR TRANSFER", "All courses in this section are required".
    # Deliberately NOT counted: "Minimum grade required: C" and "Placement
    # exam required", which are about grades and exams, not about the course.
    about_something_else = any(word in lowered for word in ("grade", "exam", "minimum", "gpa"))
    if re.search(r"\brequired\b", lowered) and not about_something_else:
        return "required"
    return None


def _level(group, sections, rows):
    """
    Decide whether a requirement is "required" or "recommended".

    We look for the words on the most specific label first and stop at the
    first one that says anything:
        1. labels on the course rows themselves
        2. labels on the section
        3. labels on the group
        4. the headings above the group (nearest first)
    If nothing says "recommended", it is REQUIRED. That default is on purpose:
    wrongly calling a required course optional is the worse mistake.
    """
    row_signals = []
    for row in rows:
        found = [(s, label) for label in row.labels if (s := _signal(label))]
        row_signals.append(found[0] if found else (None, ""))
    required = [reason for signal, reason in row_signals if signal == "required"]
    if required:
        return "required", required[0]
    if row_signals and all(signal == "recommended" for signal, _ in row_signals):
        return "recommended", row_signals[0][1]

    section_notes = [note for section in sections for note in section.notes]
    for text in section_notes + list(group.notes) + list(reversed(group.titles)):
        signal = _signal(text)
        if signal:
            return signal, text
    return "required", ""


# ======================================================================
# Option arithmetic
# ======================================================================

class _TooMany(Exception):
    """Raised when a requirement has too many combinations to list."""


def _tidy(options):
    """
    Clean up a list of options: sort the courses inside each, remove
    duplicates, and remove any option that is just another option plus extra
    courses (if CHEM 120 alone is enough, "CHEM 120 AND CHEM 121" adds nothing).
    """
    unique = {frozenset(option) for option in options if option}
    minimal = [o for o in unique if not any(other < o for other in unique)]
    return sorted((sorted(o) for o in minimal), key=lambda o: (len(o), o))


def _all_of(option_lists):
    """
    Options for completing ALL of several things: one option from each,
    combined. If any one of them is impossible, the whole thing is impossible.
    """
    combined = {frozenset()}
    for options in option_lists:
        if not options:
            return []
        combined = {a | frozenset(b) for a in combined for b in options}
        if len(combined) > MAX_COMBINATIONS:
            raise _TooMany()
    return _tidy(combined)


def _n_of(option_lists, count):
    """Options for completing any `count` of several things."""
    possible = [options for options in option_lists if options]
    if len(possible) < count:
        return []
    if count == 1:
        return _tidy(option for options in possible for option in options)
    combined = set()
    for chosen in itertools.combinations(possible, count):
        combined.update(frozenset(option) for option in _all_of(chosen))
        if len(combined) > MAX_COMBINATIONS:
            raise _TooMany()
    return _tidy(combined)


# ======================================================================
# Small helpers
# ======================================================================

def _unpack(value):
    """ASSIST stores several fields as JSON *text*; turn them into data."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


def _clean(text):
    """Tidy a piece of ASSIST text: no HTML, no stray spaces."""
    if text is None:
        return ""
    text = re.sub(r"<[^>]+>", " ", str(text))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _contents(attributes):
    """ASSIST's small-print labels come as [{"content": "..."}]; get the text."""
    ordered = sorted(attributes or [], key=lambda a: a.get("position") or 0)
    return [text for a in ordered if (text := _clean(a.get("content")))]


def _unique(items):
    """Remove repeats, keep the original order."""
    return list(dict.fromkeys(items))


def _code(course):
    """{"prefix": "MATH", "courseNumber": "192"} -> "MATH 192"."""
    return _clean(f"{course.get('prefix') or ''} {course.get('courseNumber') or ''}")


def _course(raw):
    low, high = raw.get("minUnits"), raw.get("maxUnits")
    if low is None:
        units = ""
    elif high is None or high == low:
        units = f"{low:g}"
    else:
        units = f"{low:g}-{high:g}"
    return Course(
        code=_code(raw), title=_clean(raw.get("courseTitle")), units=units,
        subject=_clean(raw.get("prefixDescription")),
    )


def _latest_name(institution):
    names = institution.get("names") or []
    if not names:
        return ""
    return _clean(max(names, key=lambda n: n.get("fromYear") or 0).get("name"))


def _agreement_url(year_id, sending_id, receiving_id, key):
    """Link that opens this same agreement on assist.org."""
    if not key:
        return ""
    query = urllib.parse.urlencode({
        "year": year_id, "institution": sending_id, "agreement": receiving_id,
        "agreementType": "to", "viewAgreementsOptions": "true", "view": "agreement",
        "viewBy": "major", "viewSendingAgreements": "false", "viewByKey": key,
    })
    return f"https://assist.org/transfer/results?{query}"


"""
agreement_parser.py  --  STEP 2 of 4: make sense of one ASSIST agreement.

WHAT THIS FILE DOES (plain English)
-----------------------------------
assist_api.py hands us one agreement exactly as ASSIST stores it: a deeply
nested blob built for ASSIST's own web page. This file turns that blob into a
short list of plain facts called REQUIREMENTS, for example:

    "Berkeley requires MATH 51.  At DVC that is: MATH 192."
    "Berkeley requires MATH 54.  At DVC that is: MATH 194 AND MATH 294."
    "Berkeley requires 1 course from this list of 10. At DVC, any one of:
     BIOL 130, BIOL 131, CHEM 120, ..."

HOW AN ASSIST AGREEMENT IS ORGANISED
------------------------------------
Picture the agreement page on assist.org, top to bottom:

    HEADING        e.g. "REQUIRED COURSES FOR ADMISSION"
      GROUP        a box, optionally with an instruction such as
                   "Complete A, B, and C" or "Complete 1 course from the following"
        SECTION    a lettered block (A, B, C...) inside the box, which may have
                   its own instruction ("Complete 1 course from the following")
          ROW      one line: university course on the left, the community
                   college course(s) that count for it on the right

ASSIST stores this in two separate lists that we stitch back together:
    templateAssets  = the left side and the layout (headings, groups, rows)
    articulations   = the right side (which community college courses count),
                      matched to rows by an id number

THE ONE IDEA TO UNDERSTAND: "OPTIONS"
-------------------------------------
Every requirement ends up with a list of OPTIONS. Each option is a set of
community college courses that, taken together, satisfies the requirement.

    [["MATH 192"]]                         one way: take MATH 192
    [["MATH 194", "MATH 294"]]             one way: take BOTH   (an AND)
    [["ENGL C1000"], ["ENGL 122AL"]]       two ways: take EITHER (an OR)
    [["COMSC 140"], ["COMSC 240", "MATH 192"]]
                                           either COMSC 140, or both of the others
    []                                     no way: not offered at this college

merger.py (step 3) compares these option lists across universities.

WHEN WE REFUSE TO GUESS
-----------------------
Some instructions cannot be reduced to options safely, e.g. "Complete 14 units
from this section", or "Complete 1 sequence from the following" when ASSIST
does not say which rows form a sequence. Those requirements get kind "review":
they are still shown, exactly as ASSIST words them, but are never merged or
simplified. Saying "check this one yourself" is better than a confident wrong
answer about which classes to take.
"""
