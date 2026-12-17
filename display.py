"""
display.py  --  STEP 4 of 4: show the plan in the terminal.

WHAT THIS FILE DOES (plain English)
-----------------------------------
merger.py produces a Plan: a list of cards plus two side lists. This file
only decides how that looks as text. It makes no decisions about courses.

The output has up to five parts, in this order:

    1. Your targets           the universities + majors, each with a short tag
    2. REQUIRED               cards at least one university requires
    3. RECOMMENDED            cards that are only recommended
    4. NOT OFFERED            requirements with no course at your college
    5. CHECK THESE YOURSELF   instructions this tool refuses to interpret

A card looks like one of these:

     3. MATH 292  Analytic Geometry and Calculus III (5 units)    [UCB] [UCLA]
           one course, counts for two universities

     4. MATH 194 AND MATH 294  (take both)                        [UCB]
           an AND: this university wants both for one requirement

     7. CHOOSE 1 of these 3 options                               [UCB] [UCLA]
           an OR: any one of the listed options satisfies everyone tagged

Under each card, one line per university says what THAT university calls the
requirement, so you can find it on assist.org.
"""

import textwrap

from merger import summarize

# How many options of a long OR-list to print before "... and N more".
MAX_OPTIONS_SHOWN = 12
# Lists this short are printed in full even without --details.
SHORT_LIST = 6

_COLORS = ["36", "35", "33", "32", "34", "31"]     # one per university tag


class _Painter:
    """Adds colour codes when colour is switched on; otherwise leaves text alone."""

    def __init__(self, enabled, tags):
        self.enabled = enabled
        self.tag_colors = {tag: _COLORS[i % len(_COLORS)] for i, tag in enumerate(tags)}

    def _wrap(self, code, text):
        return f"\033[{code}m{text}\033[0m" if self.enabled else text

    def bold(self, text):
        return self._wrap("1", text)

    def dim(self, text):
        return self._wrap("2", text)

    def warn(self, text):
        return self._wrap("33", text)

    def tag(self, tag):
        return self._wrap("1;" + self.tag_colors.get(tag, "37"), f"[{tag}]")

    def name(self, tag, width):
        """A university tag used as a row label, padded to line up."""
        return self._wrap(self.tag_colors.get(tag, "37"), tag.ljust(width))


def render(plan, details=False, color=False, width=100):
    """Return the whole plan as one block of text."""
    paint = _Painter(color, [target.tag for target in plan.targets])
    tag_width = max((len(target.tag) for target in plan.targets), default=4)
    out = []

    def rule(char="="):
        out.append(char * width)

    def heading(title, explanation=""):
        out.append("")
        rule("-")
        out.append(paint.bold(title))
        for line in textwrap.wrap(explanation, width - 2):
            out.append(paint.dim(line))
        rule("-")

    # ---- 1. targets ---------------------------------------------------
    rule()
    out.append(paint.bold(f"TRANSFER PLAN   from {plan.college}"))
    rule()
    out.append("Your targets:")
    for target in plan.targets:
        pad = " " * (tag_width - len(target.tag))
        out.append(f"  {paint.tag(target.tag)}{pad}  {target.school}")
        out.extend(_wrapped(f"{target.major}  ({target.year})", tag_width + 6, width))
    out.append("")
    out.append(paint.dim("Each numbered card is one thing to take at " + plan.college + "."))
    out.append(paint.dim("The [TAGS] on a card are the universities it counts for."))

    # ---- 2 + 3. the cards ----------------------------------------------
    sections = [
        ("required", "REQUIRED",
         "At least one of your universities requires these."),
        ("recommended", "RECOMMENDED",
         "Not required by any of your universities, but recommended "
         "(ASSIST: 'strongly recommended', 'not required for admission', ...)."),
    ]
    for level, title, explanation in sections:
        cards = [card for card in plan.cards if card.level == level]
        if not cards:
            continue
        heading(f"{title}  ({len(cards)})", explanation)
        for card in cards:
            out.append("")
            out.extend(_card(card, plan, paint, tag_width, details, width))

    # ---- 4. not offered -------------------------------------------------
    if plan.unavailable:
        heading(
            f"NOT OFFERED AT {plan.college.upper()}  ({len(plan.unavailable)})",
            "These are on your universities' lists, but ASSIST shows no course "
            "at your college for them. Nothing to take here; ask a counselor "
            "whether to take them elsewhere or after transfer.",
        )
        label_width = min(34, max(len(m.label) for m in plan.unavailable))
        for member in plan.unavailable:
            if member.kind == "choose":
                reason = "none of the listed courses is offered"
            else:
                reason = member.sections[0].rows[0].sending
            level = "" if member.level == "required" else paint.dim("  (recommended)")
            out.append(
                f"  {paint.name(member.tag, tag_width)}  "
                f"{_cut(member.label, label_width).ljust(label_width)}  {reason}{level}"
            )
            for note in _row_notes(member):
                out.extend(_wrapped(f"note: {note}", tag_width + 6, width, paint.dim))

    # ---- 5. needs a human -----------------------------------------------
    if plan.review:
        heading(
            f"CHECK THESE YOURSELF ON ASSIST  ({len(plan.review)})",
            "ASSIST words these in a way this tool will not guess at (for "
            "example 'complete 8 units from...'). They are shown as ASSIST "
            "lists them and are NOT included in the cards above.",
        )
        for member in plan.review:
            out.append("")
            level = "required" if member.level == "required" else "recommended"
            out.append(f"  {paint.tag(member.tag)}  {member.heading or '(no heading)'}  ({level})")
            if member.instruction:
                out.append(f"      ASSIST says: {paint.bold(member.instruction)}")
            out.extend(_wrapped(f"not interpreted because: {member.review_reason}", 6, width, paint.dim))
            out.extend(_assist_rows(member, 6, width, paint, full=details))

    # ---- links + summary -------------------------------------------------
    if any(target.url for target in plan.targets):
        heading("THE OFFICIAL AGREEMENTS ON ASSIST.ORG")
        for target in plan.targets:
            out.append(f"  {paint.tag(target.tag)}  {_cut(target.major, width - len(target.tag) - 6)}")
            out.append(f"  {target.url}")
    out.append("")
    rule()
    out.extend(_summary(plan, paint))
    rule()
    return "\n".join(out)


# ----------------------------------------------------------------------
# One card
# ----------------------------------------------------------------------

def _card(card, plan, paint, tag_width, details, width):
    lines = []
    number = f"{card.number:>3}. "
    indent = " " * 7
    tags = " ".join(paint.tag(tag) for tag in card.tags)
    plain_tags_length = sum(len(tag) + 2 for tag in card.tags) + len(card.tags) - 1

    only = card.members[0] if len(card.members) == 1 else None
    as_assist_list = only is not None and only.kind == "choose" and card.kind == "choice"

    # ---- headline ----
    room = width - len(number) - plain_tags_length - 2
    if card.kind == "course":
        code = card.options[0][0]
        info = _course_info(plan, code, max(20, room - len(code) - 2))
        title = f"{paint.bold(code)}  {info}"
        plain_length = len(code) + 2 + len(info)
    elif card.kind == "and":
        text = " AND ".join(card.options[0])
        how_many = "(take both)" if len(card.options[0]) == 2 else f"(take all {len(card.options[0])})"
        title = f"{paint.bold(text)}  {how_many}"
        plain_length = len(text) + 2 + len(how_many)
    elif as_assist_list:
        text = f"CHOOSE: {only.instruction}"
        title, plain_length = paint.bold(text), len(text)
    else:
        text = f"CHOOSE 1 of these {len(card.options)} options"
        title, plain_length = paint.bold(text), len(text)
    gap = max(2, width - len(number) - plain_length - plain_tags_length)
    lines.append(f"{number}{title}{' ' * gap}{tags}")

    # ---- what to take ----
    if card.kind == "and":
        for code in card.options[0]:
            lines.append(f"{indent}{code.ljust(12)} {_course_info(plan, code, width - len(indent) - 13)}")
    elif as_assist_list:
        # One university's pick-from-a-list requirement: show it as ASSIST does.
        lines.extend(_assist_rows(only, len(indent), width, paint, full=details))
        if any(len(option) > 1 for option in card.options):
            # The list involves combinations, so spell out what actually works.
            lines.append(f"{indent}Ways to complete this at {plan.college}:")
            lines.extend(_option_lines(card, plan, paint, indent, details, width))
    elif card.kind == "choice":
        lines.extend(_option_lines(card, plan, paint, indent, details, width))
        if len(card.tags) > 1:
            lines.append(paint.dim(f"{indent}(any one of these counts for all of: {', '.join(card.tags)})"))

    # ---- which university calls it what ----
    note_indent = len(indent) + tag_width + 2
    for tag in card.tags:
        members = [member for member in card.members if member.tag == tag]
        names = []
        for member in members:
            if member.kind == "choose" and not as_assist_list:
                rows = sum(len(section.rows) for section in member.sections)
                names.append(f'its "{member.instruction}" list ({rows} rows)')
            elif member.kind == "choose":
                names.append("the list above")
            else:
                names.append(member.label)
        text = ", ".join(names)
        if card.level == "required" and all(m.level == "recommended" for m in members):
            text += f"   (only recommended by {tag})"
        lines.extend(_wrapped(text, len(indent), width, first=f"{indent}{paint.name(tag, tag_width)}  ",
                              hang=tag_width + 2))

        extras = []      # small print for this university, without repeats
        for member in members:
            # Options this university accepts that the others on the card do not.
            extra = [o for o in member.options if o not in card.options]
            if extra and (details or len(extra) <= SHORT_LIST):
                listed = ", ".join(" AND ".join(o) for o in extra)
                extras.append((f"{tag} alone would also accept: {listed}", paint.dim))
            elif extra:
                extras.append((f"{tag} alone would also accept {len(extra)} other options (add --details)", paint.dim))
            for note in _row_notes(member, card if not as_assist_list else None):
                extras.append((f"note: {note}", paint.warn))
            if details:
                extras.append((f"ASSIST heading: {member.heading or '(none)'}", paint.dim))
                if member.level_reason and member.level_reason != member.heading:
                    extras.append((f'{member.level} because ASSIST says: "{member.level_reason}"', paint.dim))
                for note in member.notes:
                    if note != member.level_reason:
                        extras.append((f"note: {note}", paint.dim))
        for text, style in dict.fromkeys(extras):
            lines.extend(_wrapped(text, note_indent, width, style))
        if details and not as_assist_list:
            for member in members:
                if member.kind == "choose":
                    lines.extend(_assist_rows(member, note_indent, width, paint, full=True))

    # ---- pointers to other cards ----
    for code, numbers in card.overlaps.items():
        others = ", ".join(_card_reference(plan, n) for n in numbers)
        if card.kind == "course":
            lines.append(paint.dim(f"{indent}-> also part of {others}"))
        elif card.kind == "and":
            lines.append(paint.dim(f"{indent}-> {code} is also on {others}"))
        else:
            lines.append(f"{indent}tip: {code} is already on your list: {others}")
            # If that other card is for the SAME university, the course would
            # have to count for two of its requirements. We do not assume it can.
            same = [tag for tag in card.tags if any(tag in plan.cards[n - 1].tags for n in numbers)]
            if same:
                lines.append(paint.dim(
                    f"{indent}     (ask whether {', '.join(same)} lets one course count for both requirements)"
                ))
    return lines


def _option_lines(card, plan, paint, indent, details, width):
    """The 'o COURSE  title (units)' lines of a CHOOSE card."""
    lines = []
    shown = card.options if details else card.options[:MAX_OPTIONS_SHOWN]
    for option in shown:
        lines.extend(_wrapped(_option_text(plan, option, width - len(indent) - 2), len(indent) + 2,
                              width, first=f"{indent}o "))
    if len(shown) < len(card.options):
        lines.append(paint.dim(
            f"{indent}... and {len(card.options) - len(shown)} more (add --details to list them all)"
        ))
    return lines


def _card_reference(plan, number):
    card = plan.cards[number - 1]
    return f"card {number} ({', '.join(card.tags)})"


def _option_text(plan, option, room):
    if len(option) == 1:
        return f"{option[0].ljust(12)} {_course_info(plan, option[0], room - 13)}"
    return " AND ".join(option) + ("  (both)" if len(option) == 2 else f"  (all {len(option)})")


def _course_info(plan, code, room=200):
    """'Analytic Geometry and Calculus I (5 units)', shortened to fit `room`."""
    course = plan.courses.get(code)
    if course is None:
        return ""
    units = f" ({course.units} units)" if course.units else ""
    return f"{_cut(course.title, room - len(units))}{units}"


def _row_notes(member, card=None):
    """
    ASSIST's small-print on the rows of a requirement.

    For a long pick-from-a-list requirement merged onto a card, only the
    notes for rows that involve the card's courses are returned.
    """
    wanted = {code for option in card.options for code in option} if card else None
    notes = []
    for section in member.sections:
        for row in section.rows:
            if wanted is not None and member.kind == "choose":
                row_codes = {code for option in row.options for code in option}
                if not (row_codes & wanted):
                    continue
            for note in row.notes:
                if note != member.level_reason and note not in notes:
                    notes.append(note)
    return notes


def _assist_rows(member, indent, width, paint, full):
    """
    Print a requirement the way ASSIST lays it out:
        university course   <-   community college course(s)
    """
    lines = []
    pad = " " * indent
    several = len(member.sections) > 1
    left = min(40, max((len(row.receiving) for s in member.sections for row in s.rows), default=10))
    for section in member.sections:
        if several or section.instruction:
            label = f"Section {section.letter}" if several else ""
            if section.instruction and section.instruction != member.instruction:
                label = f"{label}: {section.instruction}".strip(": ")
            if label:
                lines.append(f"{pad}{paint.dim(label)}")
        for row in section.rows:
            sending = row.sending
            room = max(30, width - indent - left - 8)
            if not full and len(sending) > room * 2:
                sending = _cut(sending, room * 2 - 28) + " (add --details for all)"
            name = _cut(row.receiving, left).ljust(left)
            chunks = textwrap.wrap(sending, room) or [""]
            if not row.options and not row.review_reason:
                chunks = [paint.dim(chunk) for chunk in chunks]
            lines.append(f"{pad}  {name}  <-  {chunks[0]}")
            for chunk in chunks[1:]:
                lines.append(f"{pad}  {' ' * left}      {chunk}")
            if row.review_reason:
                lines.append(paint.dim(f"{pad}  {' ' * left}      ({row.review_reason})"))
            if full:
                for note in row.notes:
                    lines.extend(_wrapped(f"note: {note}", indent + left + 8, width, paint.dim))
    return lines


def _summary(plan, paint):
    numbers = summarize(plan)
    lines = [paint.bold("SUMMARY")]
    for level, title in (("required", "Required"), ("recommended", "Recommended")):
        part = numbers[level]
        courses = len(part["definite_courses"])
        if not courses and not part["choices_to_make"]:
            continue
        low, high = part["units_low"], part["units_high"]
        units = f"{low:g}" if low == high else f"{low:g}-{high:g}"
        parts = []
        if courses:
            extra = "" if level == "required" else " more"
            parts.append(f"{courses}{extra} course{'s' if courses != 1 else ''} with no choice involved ({units} units)")
        if part["choices_to_make"]:
            parts.append(f"{part['choices_to_make']} CHOOSE card{'s' if part['choices_to_make'] != 1 else ''}")
        lines.append(f"  {title}: " + ", plus ".join(parts))
    if numbers["not_offered"]:
        lines.append(f"  Not offered at {plan.college}: {numbers['not_offered']} requirement(s), listed above")
    if numbers["needs_review"]:
        lines.append(f"  Need your own check on ASSIST: {numbers['needs_review']} requirement(s), listed above")
    lines.append(paint.dim("  This is a planning aid built from assist.org data. Confirm with a counselor"))
    lines.append(paint.dim("  and the official agreements (links above) before choosing classes."))
    return lines


# ----------------------------------------------------------------------
# Text helpers
# ----------------------------------------------------------------------

def _cut(text, length):
    """Shorten text to `length` characters, ending in '...' if cut."""
    return text if len(text) <= length else text[: max(0, length - 3)] + "..."


def _wrapped(text, indent, width, style=None, first=None, hang=0):
    """
    Wrap long text onto several lines, all starting `indent` spaces in.
    `first` replaces the indent on the first line (used for row labels).
    """
    room = max(30, width - indent - hang)
    chunks = textwrap.wrap(text, room) or [""]
    lines = []
    for index, chunk in enumerate(chunks):
        prefix = first if (index == 0 and first is not None) else " " * (indent + hang)
        lines.append(prefix + (style(chunk) if style else chunk))
    return lines
