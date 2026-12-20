import argparse
import datetime
import difflib
import json
import os
import shutil
import sys

from agreement_parser import parse_agreement
from assist_api import AssistClient, AssistError, current_name
from display import render
from finder import find_majors, find_schools
from merger import build_plan


class Problem(Exception):
    """Something the user needs to fix (a name we could not match, etc.)."""


def say(message=""):
    """Progress messages go to the 'error' channel so they never mix into the plan."""
    print(message, file=sys.stderr)


def interactive():
    """True when a person is at the keyboard (so we may ask questions)."""
    return sys.stdin.isatty()


# ----------------------------------------------------------------------
# Matching what was typed to one school / major
# ----------------------------------------------------------------------

def choose_one(what, typed, matches, everything, name_of):
    """
    Settle on exactly one entry.

    One match: use it. Several: ask which (or stop and list them if nobody is
    at the keyboard). None: stop and suggest the closest names.
    """
    if len(matches) == 1:
        return matches[0]

    if not matches:
        names = [name_of(entry) for entry in everything]
        close = difflib.get_close_matches(typed, names, n=5, cutoff=0.4)
        hint = "\n  Did you mean:\n" + "\n".join(f"    - {n}" for n in close) if close else ""
        raise Problem(f'No {what} matches "{typed}".{hint}')

    listing = "\n".join(f"  {i:>3}. {name_of(entry)}" for i, entry in enumerate(matches, 1))
    if not interactive():
        raise Problem(
            f'"{typed}" matches more than one {what}. Please be more specific:\n{listing}'
        )
    say(f'\n"{typed}" matches more than one {what}:\n{listing}')
    while True:
        answer = input(f"Which one? (1-{len(matches)}) ").strip()
        if answer.isdigit() and 1 <= int(answer) <= len(matches):
            return matches[int(answer) - 1]
        say("Please type one of the numbers above.")


def year_label(years_by_id, year_id):
    """77 -> '2026-2027'."""
    fall = years_by_id.get(year_id)
    return f"{fall}-{fall + 1}" if fall else f"year #{year_id}"


def pick_year(wanted_fall_year, available_ids, years_by_id, school):
    """
    Which academic year's agreement to use for one university.
    Returns the candidate year ids, best first.
    """
    available = sorted(available_ids, reverse=True)         # newest first
    if wanted_fall_year is None:
        return available
    matching = [y for y in available if years_by_id.get(y) == wanted_fall_year]
    if not matching:
        have = ", ".join(year_label(years_by_id, y) for y in available[:6])
        raise Problem(
            f"ASSIST has no {wanted_fall_year}-{wanted_fall_year + 1} agreements with {school}. "
            f"Newest available: {have}"
        )
    return matching


def parse_year(text):
    """'2026', '2026-27' and '2026-2027' all mean the year starting fall 2026."""
    if text is None:
        return None
    first = text.strip().split("-")[0]
    if not (first.isdigit() and len(first) == 4):
        raise Problem(f'--year should look like 2026 (meaning 2026-2027), not "{text}".')
    return int(first)


# ----------------------------------------------------------------------
# The main steps
# ----------------------------------------------------------------------

def majors_for(client, college, school, wanted_year, years_by_id, partner_years):
    """
    The list of majors ASSIST has between the college and one university,
    for the newest year that has any (or the year asked for).
    Returns (year_id, majors).
    """
    school_name = current_name(school)
    available = partner_years.get(school["id"])
    if not available:
        raise Problem(
            f"ASSIST has no agreements between {current_name(college)} and {school_name}."
        )
    candidates = pick_year(wanted_year, available, years_by_id, school_name)
    # The newest year is sometimes listed before any majors are published
    # for it, so fall back a few years if a year turns out to be empty.
    for year_id in candidates[:4]:
        majors = client.list_majors(year_id, college["id"], school["id"])
        if majors:
            return year_id, majors
    raise Problem(f"ASSIST lists no major agreements between {current_name(college)} and {school_name}.")


def ask_questions():
    """Interactive mode: ask for the college and the targets."""
    say("ASSIST transfer planner. Answer the questions; press Enter on an empty line to finish.\n")
    college = input("Your community college: ").strip()
    targets = []
    while True:
        school = input(f"University #{len(targets) + 1} (or just Enter if done): ").strip()
        if not school:
            break
        major = input(f"  Major at {school}: ").strip()
        targets.append([school, major])
    return college, targets


def run(args):
    client = AssistClient(refresh=args.refresh, offline=args.offline, verbose=args.verbose)

    college_text, targets = args.college, args.to or []
    if not college_text and not targets and not args.majors:
        if not interactive():
            raise Problem('Nothing to do. Example:\n  python3 transfer_plan.py --from "Diablo Valley College" '
                          '--to "UC Berkeley" "EECS" --to "UCLA" "Computer Science"')
        college_text, targets = ask_questions()
    if not college_text:
        raise Problem('Please say which community college you attend: --from "Diablo Valley College"')

    say("Looking up schools on assist.org ...")
    institutions = client.institutions()
    years_by_id = {year["id"]: year["fallYear"] for year in client.academic_years()}
    wanted_year = parse_year(args.year)

    colleges = [i for i in institutions if i.get("isCommunityCollege")]
    universities = [i for i in institutions if not i.get("isCommunityCollege")]
    college = choose_one(
        "community college", college_text,
        find_schools(institutions, college_text, community_college=True),
        colleges, current_name,
    )
    partner_years = client.partner_years(college["id"])

    def find_university(text):
        return choose_one(
            "university", text,
            find_schools(institutions, text, community_college=False),
            universities, current_name,
        )

    # --majors: just list what ASSIST has, then stop.
    if args.majors:
        school = find_university(args.majors)
        year_id, majors = majors_for(client, college, school, wanted_year, years_by_id, partner_years)
        print(f"Majors from {current_name(college)} to {current_name(school)} "
              f"({year_label(years_by_id, year_id)}):")
        for major in sorted(majors, key=lambda m: m["label"].lower()):
            print(f"  {major['label']}")
        return

    if not targets:
        raise Problem('Add at least one target: --to "UC Berkeley" "EECS"')

    agreements = []
    for school_text, major_text in targets:
        school = find_university(school_text)
        year_id, majors = majors_for(client, college, school, wanted_year, years_by_id, partner_years)
        major = choose_one(
            f"major at {current_name(school)}", major_text,
            find_majors(majors, major_text), majors, lambda m: m["label"],
        )
        say(f"Getting {current_name(school)}: {major['label']} ({year_label(years_by_id, year_id)}) ...")
        agreements.append(parse_agreement(client.get_agreement(major["key"]), major["key"]))

    plan = build_plan(agreements)

    use_color = sys.stdout.isatty() and not args.no_color and not os.environ.get("NO_COLOR")
    width = max(80, min(110, shutil.get_terminal_size((100, 24)).columns))
    print(render(plan, details=args.details, color=use_color, width=width))

    if args.json:
        data = plan.to_dict()
        data["generated_at"] = datetime.datetime.now().isoformat(timespec="seconds")
        data["source"] = "https://assist.org"
        with open(args.json, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2)
        say(f"\nSaved the plan as data: {args.json}")

    if not args.college:
        # Interactive run: show how to repeat it without the questions.
        again = f'python3 transfer_plan.py --from "{current_name(college)}"'
        for agreement in agreements:
            again += f' --to "{agreement.school}" "{agreement.major}"'
        say(f"\nTo run this again without the questions:\n  {again}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="See the community college courses for several transfer targets in one list "
                    "(data from assist.org).",
        epilog='Example: python3 transfer_plan.py --from "Diablo Valley College" '
               '--to "UC Berkeley" "EECS" --to "UCLA" "Computer Science"',
    )
    parser.add_argument("--from", dest="college", metavar="COLLEGE",
                        help='your community college, e.g. "Diablo Valley College" or DVC')
    parser.add_argument("--to", nargs=2, action="append", metavar=("UNIVERSITY", "MAJOR"),
                        help='a target, e.g. --to "UC Berkeley" "EECS" (repeat for each target)')
    parser.add_argument("--year", help="academic year to use, e.g. 2026 for 2026-2027 (default: newest)")
    parser.add_argument("--details", action="store_true",
                        help="show each university's complete list under every card")
    parser.add_argument("--json", metavar="FILE", help="also save the plan to FILE as JSON")
    parser.add_argument("--majors", metavar="UNIVERSITY",
                        help="list the majors ASSIST has for this university, then stop")
    parser.add_argument("--offline", action="store_true",
                        help="never contact assist.org; use only data saved by earlier runs")
    parser.add_argument("--refresh", action="store_true",
                        help="ignore saved data and download again")
    parser.add_argument("--no-color", action="store_true", help="plain text, no colours")
    parser.add_argument("--verbose", action="store_true", help="show every request made to assist.org")
    args = parser.parse_args(argv)

    try:
        run(args)
    except (Problem, AssistError) as problem:
        say(f"\nProblem: {problem}")
        return 1
    except KeyboardInterrupt:
        say("\nStopped.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())


#!/usr/bin/env python3
"""
transfer_plan.py  --  THE PROGRAM YOU RUN.

WHAT IT DOES (plain English)
----------------------------
You say which community college you attend and which universities + majors
you are aiming for. It downloads those agreements from assist.org and prints
ONE combined list of the courses to take, instead of one ASSIST tab per
university.

HOW TO RUN IT
-------------
Easiest: answer the questions.

    python3 transfer_plan.py

Or put everything on one line (each --to takes a university and a major):

    python3 transfer_plan.py --from "Diablo Valley College" \\
        --to "UC Berkeley" "EECS" \\
        --to "UCLA" "Computer Science" \\
        --to "UC San Diego" "Computer Science"

Useful extras:

    --details          show every university's full list under each card
    --json plan.json   also save the plan as a data file (for the web app)
    --majors "UCLA"    just list the majors ASSIST has for that university
    --year 2025        use the 2025-2026 agreements instead of the newest
    --offline          do not contact ASSIST; use only previously saved data
    --refresh          ignore saved data and download everything again

HOW THE PIECES FIT TOGETHER
---------------------------
    1. assist_api.py        downloads data from assist.org (and saves a copy)
    2. agreement_parser.py  turns one agreement into plain requirements
    3. merger.py            combines the universities into cards
    4. display.py           prints the cards
    finder.py               matches what you type to ASSIST's official names
This file just runs those steps in order.
"""