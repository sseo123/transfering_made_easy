"""
plan_service.py  --  check a plan request and build the combined list.

The API routes and the command line tool both use this class. It looks up
schools, years, and majors through AssistClient, then asks the parser and
merger to build the plan. Those two files stay unchanged.
"""

from datetime import date

from agreement_parser import parse_agreement
from assist_api import current_name
from assist_source import agreement_path, majors_path
from merger import build_plan
from settings import MAX_UNIVERSITIES


class PlanProblem(Exception):
    """A request the student or caller needs to fix."""

    def __init__(self, message, status=400, extra=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.extra = extra or {}


def year_label(years_by_id, year_id):
    """77 -> '2026-2027'."""
    fall = years_by_id.get(year_id)
    return f"{fall}-{fall + 1}" if fall else f"year #{year_id}"


def pick_year(wanted_fall_year, available_ids, years_by_id, school):
    """
    Which academic year's agreement to use for one university.
    Returns the candidate year ids, best first.
    """
    available = sorted(available_ids, reverse=True)
    if wanted_fall_year is None:
        return available
    matching = [y for y in available if years_by_id.get(y) == wanted_fall_year]
    if not matching:
        have = ", ".join(year_label(years_by_id, y) for y in available[:6])
        raise PlanProblem(
            f"ASSIST has no {wanted_fall_year}-{wanted_fall_year + 1} agreements with {school}. "
            f"Newest available: {have}",
            status=404,
        )
    return matching


def majors_for(client, college, school, wanted_year, years_by_id, partner_years):
    """
    The list of majors ASSIST has between the college and one university,
    for the newest year that has any (or the year asked for).
    Returns (year_id, majors).
    """
    school_name = current_name(school)
    available = partner_years.get(school["id"])
    if not available:
        raise PlanProblem(
            f"ASSIST has no agreements between {current_name(college)} and {school_name}.",
            status=404,
        )
    candidates = pick_year(wanted_year, available, years_by_id, school_name)
    for year_id in candidates[:4]:
        majors = client.list_majors(year_id, college["id"], school["id"])
        if majors:
            return year_id, majors
    raise PlanProblem(
        f"ASSIST lists no major agreements between {current_name(college)} and {school_name}.",
        status=404,
    )


def school_payload(institution):
    return {
        "id": institution["id"],
        "name": current_name(institution),
        "code": (institution.get("code") or "").strip(),
    }


class PlanService:
    """One place to answer lookup routes and to build a plan."""

    def __init__(self, client):
        self.client = client

    def institution_or_problem(self, institution_id, community_college):
        for item in self.client.institutions():
            if item.get("id") == institution_id and bool(item.get("isCommunityCollege")) == community_college:
                return item
        kind = "community college" if community_college else "university"
        raise PlanProblem(f"No {kind} with id {institution_id}.", status=404)

    def years(self):
        rows = self.client.academic_years()
        ordered = sorted(rows, key=lambda row: row.get("fallYear") or 0, reverse=True)
        today = date.today()
        current_fall = today.year if today.month >= 8 else today.year - 1
        default = next(
            (row for row in ordered if row.get("fallYear") == current_fall),
            ordered[0] if ordered else None,
        )
        return {
            "default_year_id": default["id"] if default else None,
            "years": [
                {
                    "id": row["id"],
                    "fallYear": row["fallYear"],
                    "label": f"{row['fallYear']}-{row['fallYear'] + 1}",
                }
                for row in ordered
            ],
        }

    def colleges(self):
        institutions = self.client.institutions()
        rows = [school_payload(item) for item in institutions if item.get("isCommunityCollege")]
        rows.sort(key=lambda row: row["name"].lower())
        return {"colleges": rows}

    def universities(self, college_id, year_id):
        institutions = self.client.institutions()
        college = self.institution_or_problem(college_id, True)
        partner_years = self.client.partner_years(college["id"])
        by_id = {item["id"]: item for item in institutions}
        rows = []
        for university_id, year_ids in partner_years.items():
            if year_id not in year_ids:
                continue
            institution = by_id.get(university_id)
            if not institution or institution.get("isCommunityCollege"):
                continue
            rows.append(school_payload(institution))
        rows.sort(key=lambda row: row["name"].lower())
        return {"universities": rows, "college": school_payload(college)}

    def majors(self, college_id, university_id, year_id):
        college = self.institution_or_problem(college_id, True)
        university = self.institution_or_problem(university_id, False)
        years_by_id, partner_years = self._years(college, year_id)
        used_year, found = majors_for(
            self.client, college, university, years_by_id.get(year_id), years_by_id, partner_years
        )
        labels = sorted(found, key=lambda major: major["label"].lower())
        return {
            "year_id": used_year,
            "year": year_label(years_by_id, used_year),
            "majors": [{"key": major["key"], "label": major["label"]} for major in labels],
        }

    def build(self, college_id, year_id, targets):
        """
        targets: iterable of objects or dicts with university_id and major_key.
        Returns the same plan dict the API already returned.
        """
        pairs = self.chosen_targets(targets)
        college = self.institution_or_problem(college_id, True)
        years_by_id, partner_years = self._years(college, year_id)
        agreements = [
            self._agreement(college, years_by_id, partner_years, year_id, pair) for pair in pairs
        ]

        data = build_plan(agreements).to_dict()
        data["college_id"] = college["id"]
        data["year_id"] = year_id
        data["requested_year"] = year_label(years_by_id, year_id)
        return data

    def agreement(self, college_id, year_id, target):
        """
        One university's agreement, parsed. Downloads whatever isn't saved
        yet, so building the plan afterwards has nothing left to fetch.
        """
        college = self.institution_or_problem(college_id, True)
        (pair,) = self.target_pairs([target])
        return self._agreement(college, *self._years(college, year_id), year_id, pair)

    def require_saved(self, college_id, year_id, targets):
        """
        Refuse a plan that would need a download. AgreementLoader is the only
        way to start one, so no request can get past the visitor limits.
        """
        pairs = self.chosen_targets(targets)
        if len(self.saved_targets(college_id, year_id, pairs)) < len(pairs):
            raise PlanProblem("Some of these agreements haven't been downloaded yet.", status=409)

    def saved_targets(self, college_id, year_id, targets):
        """The (university_id, major_key) pairs that need no download."""
        needs = {
            pair: {majors_path(year_id, college_id, pair[0]), agreement_path(pair[1])}
            for pair in self.target_pairs(targets)
        }
        if not needs:
            return set()
        saved = self.client.saved_paths(set().union(*needs.values()))
        return {pair for pair, paths in needs.items() if paths <= saved}

    def _years(self, college, year_id):
        years_by_id = {year["id"]: year["fallYear"] for year in self.client.academic_years()}
        if year_id not in years_by_id:
            raise PlanProblem(f"No academic year with id {year_id}.", status=404)
        return years_by_id, self.client.partner_years(college["id"])

    def _agreement(self, college, years_by_id, partner_years, year_id, pair):
        university_id, major_key = pair
        university = self.institution_or_problem(university_id, False)
        used_year, found = majors_for(
            self.client,
            college,
            university,
            years_by_id.get(year_id),
            years_by_id,
            partner_years,
        )
        match = next((major for major in found if major.get("key") == major_key), None)
        if match is None:
            raise PlanProblem(
                f"That major is not on the {year_label(years_by_id, used_year)} agreement "
                f"between {current_name(college)} and {current_name(university)}.",
                status=400,
                extra={"majors": [{"key": major["key"], "label": major["label"]} for major in found]},
            )
        return parse_agreement(self.client.get_agreement(match["key"]), match["key"])

    def build_from_keys(self, keys):
        """Parse and merge agreements the CLI has already chosen."""
        agreements = [parse_agreement(self.client.get_agreement(key), key) for key in keys]
        return build_plan(agreements)

    def chosen_targets(self, targets):
        """target_pairs, for a choice that makes sense as one plan."""
        pairs = self.target_pairs(targets)
        if not pairs:
            raise PlanProblem("Add at least one university and major.")
        if len(pairs) > MAX_UNIVERSITIES:
            raise PlanProblem(f"Choose up to {MAX_UNIVERSITIES} universities.")
        if len({university_id for university_id, _ in pairs}) != len(pairs):
            raise PlanProblem("Each university can be chosen only once.")
        return pairs

    @staticmethod
    def target_pairs(targets):
        """Every target as (university_id, major_key), whichever shape it arrived in."""
        pairs = []
        for target in targets:
            if isinstance(target, tuple):
                pairs.append(target)
            elif isinstance(target, dict):
                pairs.append((target["university_id"], target["major_key"]))
            else:
                pairs.append((target.university_id, target.major_key))
        return pairs
