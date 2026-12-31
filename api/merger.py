"""
merger.py  --  STEP 3 of 4: combine several universities into one plan.

WHAT THIS FILE DOES (plain English)
-----------------------------------
agreement_parser.py gives us, for each university, a list of requirements
written in terms of community college courses. This file lays those lists on
top of each other and produces CARDS. A card is one thing to do at the
community college, tagged with every university it counts for.

THE RULES (these are the decisions made with Shawn)
---------------------------------------------------
1. SAME COURSE, SEVERAL UNIVERSITIES -> ONE CARD.
   Berkeley MATH 51, UCLA MATH 31A and UCSD MATH 20A are all satisfied by
   DVC MATH 192, so there is one "MATH 192" card tagged UCB, UCLA, UCSD.

2. PARTIAL OVERLAP -> KEEP ONLY WHAT WORKS FOR EVERYONE.
   If Berkeley accepts "A or B" and UCSD accepts only "A", the card says "A",
   because A satisfies both and we do not want to take extra courses. Each
   university's complete list is kept on the card for the detailed view.

3. NOTHING IN COMMON -> SEPARATE CARDS.
   If Berkeley accepts "A or B" and UCSD accepts only "C", no single choice
   satisfies both, so they stay as two cards.

4. AND STAYS AND.
   If Berkeley needs "MATH 194 AND MATH 294" together for one requirement
   while UCLA needs each of them separately, Berkeley's AND is its own card
   (tagged UCB), and it points at the cards where those courses also appear.

5. REQUIRED BEATS RECOMMENDED.
   A card is "required" if ANY university on it requires it, even if another
   only recommends it. The card still says which is which.

Two more things this file is careful about:

* Within ONE university, two different requirements are only put on the same
  card when their option lists are identical (UCLA MATH 32A and MATH 32B are
  both "MATH 292"). We never quietly decide that one course can count twice
  toward two different pick-from-a-list requirements at the same university.

* Requirements that cannot be done at the community college at all, and
  requirements we refused to interpret, are never dropped. They go to their
  own lists (`unavailable` and `review`) so they are still shown.
"""

from dataclasses import asdict, dataclass, field


@dataclass
class Target:
    """One university + major the student is aiming for."""
    tag: str                 # short name used on cards, e.g. "UCB"
    school: str
    major: str
    year: str
    url: str                 # the agreement on assist.org


@dataclass
class Member:
    """One university's requirement, as it sits on a card."""
    tag: str                 # which university
    level: str               # "required" / "recommended" at THIS university
    level_reason: str        # ASSIST wording behind that
    heading: str             # ASSIST heading it was listed under
    kind: str                # "course", "choose" or "review"
    label: str               # what the university calls it
    instruction: str         # ASSIST's instruction, for pick-from-a-list ones
    options: list            # THIS university's complete list of options
    sections: list           # the rows, to show them as ASSIST does
    notes: list              # ASSIST's small-print
    review_reason: str = ""
    id: str = ""             # the requirement's lasting id (agreement_parser)


@dataclass
class Card:
    """One thing to do at the community college."""
    number: int
    level: str               # "required" if any university requires it
    options: list            # the options that work for EVERY university on
                             # the card. One option = nothing to choose.
    members: list            # the universities' requirements merged here
    tags: list               # the universities, in the order they were given
    overlaps: dict = field(default_factory=dict)
                             # course -> numbers of other cards where that
                             # course is definitely being taken
    covered: list = field(default_factory=list)
                             # for each option: True when every course in it
                             # is already being taken for another card

    @property
    def kind(self):
        """'course' (one course), 'and' (several, all needed) or 'choice'."""
        if len(self.options) > 1:
            return "choice"
        return "and" if len(self.options[0]) > 1 else "course"


@dataclass
class Plan:
    """Everything the display step needs."""
    college: str
    targets: list
    cards: list
    unavailable: list        # Members that cannot be done at the college
    review: list             # Members we did not interpret
    courses: dict            # college course code -> Course (title, units, subject)

    def to_dict(self):
        """The whole plan as plain data, ready to be saved as JSON."""
        data = asdict(self)
        for card, raw in zip(self.cards, data["cards"]):
            raw["kind"] = card.kind
        data["summary"] = summarize(self)
        return data


def summarize(plan):
    """
    Headline numbers for the plan.

    "Definite" courses are the ones on cards with nothing to choose. Cards
    with a choice are counted separately, because how many courses they add
    depends on what you pick.
    """
    def count(level, already=frozenset()):
        cards = [card for card in plan.cards if card.level == level]
        definite = {
            course
            for card in cards if card.kind != "choice"
            for course in card.options[0]
        } - already
        low = high = 0.0
        for course in definite:
            units = plan.courses[course].units if course in plan.courses else ""
            parts = [float(p) for p in units.split("-") if p.replace(".", "", 1).isdigit()]
            low += min(parts, default=0)
            high += max(parts, default=0)
        return {
            "definite_courses": sorted(definite),
            "units_low": low,
            "units_high": high,
            "choices_to_make": sum(1 for card in cards if card.kind == "choice"),
        }

    required = count("required")
    return {
        "required": required,
        "recommended": count("recommended", frozenset(required["definite_courses"])),
        "not_offered": len(plan.unavailable),
        "needs_review": len(plan.review),
    }


def build_plan(agreements):
    """Merge parsed agreements (one per university + major) into a Plan."""
    targets = _make_targets(agreements)
    courses = {}
    entries, unavailable, review = [], [], []

    for target, agreement in zip(targets, agreements):
        for code, course in agreement.courses.items():
            courses.setdefault(code, course)
        for requirement in agreement.requirements:
            member = Member(
                tag=target.tag,
                level=requirement.level,
                level_reason=requirement.level_reason,
                heading=requirement.heading,
                kind=requirement.kind,
                label=requirement.label,
                instruction=requirement.instruction,
                options=requirement.options,
                sections=requirement.sections,
                notes=requirement.notes,
                review_reason=requirement.review_reason,
                id=requirement.id,
            )
            if requirement.kind == "review":
                review.append(member)
            elif not requirement.options:
                unavailable.append(member)
            else:
                entries.append(member)

    clusters = _cluster(entries)

    # Order the cards: required first, then in the order the requirements
    # appear on ASSIST (first university first).
    def sort_key(cluster):
        level = _card_level(entries[i] for i in cluster["members"])
        return (0 if level == "required" else 1, min(cluster["members"]))

    tag_order = [target.tag for target in targets]
    cards = []
    for cluster in sorted(clusters, key=sort_key):
        members = [entries[i] for i in sorted(cluster["members"])]
        present = {member.tag for member in members}
        cards.append(Card(
            number=len(cards) + 1,
            level=_card_level(members),
            options=sorted((sorted(o) for o in cluster["shared"]), key=lambda o: (len(o), o)),
            members=members,
            tags=[tag for tag in tag_order if tag in present],
        ))
    _find_overlaps(cards)

    return Plan(
        college=agreements[0].college if agreements else "",
        targets=targets,
        cards=cards,
        unavailable=unavailable,
        review=review,
        courses=courses,
    )


def _cluster(entries):
    """
    Group requirements that can share a card (rules 1-4 above).

    We handle the pickiest requirements first (fewest options), so that a
    flexible requirement ("any one of these 9") joins a card that already
    exists for a course someone else strictly needs, rather than the other
    way round.

    Each cluster remembers `shared`: the options every member accepts.
    """
    def options_of(index):
        return {frozenset(option) for option in entries[index].options}

    order = sorted(range(len(entries)), key=lambda i: (len(entries[i].options), i))
    clusters = []
    for index in order:
        mine = options_of(index)

        def can_join(cluster):
            if not (cluster["shared"] & mine):
                return False          # rule 3: nothing in common
            # Same university, different option list: keep them apart.
            return not any(
                entries[other].tag == entries[index].tag and options_of(other) != mine
                for other in cluster["members"]
            )

        candidates = [cluster for cluster in clusters if can_join(cluster)]
        # Prefer a card that wants exactly the same thing; otherwise the
        # first card we have something in common with.
        exact = [cluster for cluster in candidates if cluster["shared"] == mine]
        home = (exact or candidates or [None])[0]
        if home is None:
            clusters.append({"shared": mine, "members": [index]})
        else:
            home["shared"] = home["shared"] & mine     # rule 2
            home["members"].append(index)
    return clusters


def _card_level(members):
    """Rule 5: required if any university requires it."""
    return "required" if any(m.level == "required" for m in members) else "recommended"


def _find_overlaps(cards):
    """
    Point cards at each other when they involve the same course.

    A course is "definitely being taken" when it sits on a REQUIRED card with
    no choice in it. For every other card we note:
      * overlaps: which of its courses are definitely being taken elsewhere
      * covered:  which of its options cost nothing extra, because every
                  course in the option is already being taken elsewhere
    """
    definite = {}   # course -> card numbers
    for card in cards:
        if card.level == "required" and card.kind != "choice":
            for course in card.options[0]:
                definite.setdefault(course, []).append(card.number)

    for card in cards:
        for option in card.options:
            for course in option:
                elsewhere = [n for n in definite.get(course, []) if n != card.number]
                if elsewhere:
                    card.overlaps[course] = elsewhere
        card.covered = [all(course in card.overlaps for course in option) for option in card.options]


def _make_targets(agreements):
    """Give each university + major a short, unique tag for the cards."""
    codes = [agreement.school_code or _initials(agreement.school) for agreement in agreements]
    targets = []
    for agreement, code in zip(agreements, codes):
        tag = code
        if codes.count(code) > 1:
            # Two majors at the same university: add the major to tell them apart.
            short_major = agreement.major.split(",")[0].split("/")[0].strip()[:24]
            tag = f"{code}: {short_major}"
        targets.append(Target(
            tag=tag, school=agreement.school, major=agreement.major,
            year=agreement.year, url=agreement.url,
        ))
    # Extremely unlikely, but tags must be unique: number any leftovers.
    seen = {}
    for target in targets:
        seen[target.tag] = seen.get(target.tag, 0) + 1
        if seen[target.tag] > 1:
            target.tag = f"{target.tag} #{seen[target.tag]}"
    return targets


def _initials(name):
    return "".join(word[0] for word in name.replace(",", " ").split() if word[0].isupper())
