"""
Tests for the parts you interact with: name matching (finder.py), the printed
plan (display.py), the saved-answers cache (assist_api.py) and the program as
a whole (transfer_plan.py). None of them contact assist.org.
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import load, real_agreement

import assist_api
import transfer_plan
from assist_api import AssistClient, AssistError, current_name
from display import render
from finder import find_majors, find_schools
from merger import build_plan

INSTITUTIONS = load("institutions.json")


def colleges(text):
    return [current_name(i) for i in find_schools(INSTITUTIONS, text, community_college=True)]


def universities(text):
    return [current_name(i) for i in find_schools(INSTITUTIONS, text, community_college=False)]


def majors(school, text):
    return [m["label"] for m in find_majors(load(f"dvc_majors_{school}.json")["reports"], text)]


class FindingSchools(unittest.TestCase):
    def test_community_college_by_name_initials_or_part(self):
        for typed in ("Diablo Valley College", "diablo valley", "DVC", "dvc"):
            self.assertEqual(colleges(typed), ["Diablo Valley College"], typed)
        self.assertEqual(colleges("las positas"), ["Las Positas College"])

    def test_university_by_many_spellings(self):
        berkeley = ["University of California, Berkeley"]
        for typed in ("UC Berkeley", "uc berkeley", "UCB", "berkeley", "University of California, Berkeley"):
            self.assertEqual(universities(typed), berkeley, typed)
        self.assertEqual(universities("UCLA"), ["University of California, Los Angeles"])
        self.assertEqual(universities("UC San Diego"), ["University of California, San Diego"])
        self.assertEqual(universities("ucsd"), ["University of California, San Diego"])
        self.assertEqual(universities("UC Davis"), ["University of California, Davis"])
        self.assertEqual(universities("SJSU"), ["San Jose State University"])

    def test_a_college_is_never_offered_as_a_university(self):
        # "Berkeley City College" exists, but it is not a transfer target.
        self.assertNotIn("Berkeley City College", universities("berkeley"))

    def test_ambiguous_names_return_every_candidate(self):
        found = universities("san diego")
        self.assertGreater(len(found), 1)
        self.assertIn("University of California, San Diego", found)
        self.assertIn("San Diego State University", found)

    def test_nonsense_finds_nothing(self):
        self.assertEqual(universities("hogwarts"), [])
        self.assertEqual(colleges(""), [])


class FindingMajors(unittest.TestCase):
    def test_initials(self):
        self.assertEqual(majors("ucb", "EECS"), ["Electrical Engineering & Computer Sciences, B.S."])

    def test_name_without_the_degree(self):
        self.assertEqual(majors("ucla", "Computer Science"), ["Computer Science/B.S."])
        self.assertEqual(majors("ucla", "computer science b.s."), ["Computer Science/B.S."])
        self.assertEqual(majors("ucsd", "Computer Science"), ["CSE: Computer Science B.S."])
        self.assertEqual(majors("ucd", "Computer Science & Engineering"), ["Computer Science & Engineering B.S."])

    def test_exact_official_name(self):
        self.assertEqual(majors("ucsd", "CSE: Computer Science B.S."), ["CSE: Computer Science B.S."])

    def test_vague_text_returns_every_candidate(self):
        self.assertGreater(len(majors("ucla", "engineering")), 3)
        self.assertEqual(majors("ucla", "underwater basket weaving"), [])


class PrintedPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = build_plan([
            real_agreement("dvc_to_ucb_eecs"),
            real_agreement("dvc_to_ucla_cs"),
            real_agreement("dvc_to_ucsd_cs"),
        ])
        cls.text = render(cls.plan)

    def test_sections_appear_in_order(self):
        positions = [self.text.index(title) for title in (
            "Your targets", "REQUIRED  (", "RECOMMENDED  (", "NOT OFFERED AT DIABLO VALLEY COLLEGE", "SUMMARY",
        )]
        self.assertEqual(positions, sorted(positions))

    def test_shared_course_shows_every_university(self):
        line = [l for l in self.text.splitlines() if "MATH 192  Analytic Geometry and Calculus I" in l][0]
        self.assertTrue(line.rstrip().endswith("[UCB] [UCLA] [UCSD]"), line)

    def test_and_card(self):
        self.assertIn("MATH 194 AND MATH 294  (take both)", self.text)

    def test_single_university_list_is_shown_like_assist(self):
        self.assertIn("CHOOSE: Complete 1 course from the following", self.text)
        self.assertRegex(self.text, r"BIOLOGY 1A AND BIOLOGY 1AL\s+<-\s+BIOL 130")
        self.assertRegex(self.text, r"ASTRON 7A\s+<-\s+No Course Articulated")

    def test_helpful_small_print(self):
        self.assertIn("(only recommended by UCB)", self.text)
        self.assertIn("UCB alone would also accept: ARTHS 191, DANCE 201, KINES 249", self.text)
        self.assertIn("tip: PHYS 231 is already on your list", self.text)
        self.assertIn("This course must be taken at the university after transfer", self.text)

    def test_plain_text_has_no_colour_codes_and_colour_can_be_switched_on(self):
        self.assertNotIn("\033[", self.text)
        self.assertIn("\033[", render(self.plan, color=True))

    def test_details_adds_the_full_lists(self):
        detailed = render(self.plan, details=True)
        self.assertGreater(len(detailed.splitlines()), len(self.text.splitlines()))
        self.assertIn("ASSIST heading: REQUIRED COURSES FOR ADMISSION", detailed)
        # UCSD's whole "select 1" list appears under the PHYS 130 card.
        self.assertRegex(detailed, r"CHEM 6B\s+<-\s+CHEM 120 AND CHEM 121")

    def test_lines_fit_the_requested_width(self):
        too_long = [l for l in render(self.plan, width=100).splitlines()
                    if len(l) > 100 and "https://" not in l]
        self.assertEqual(too_long, [])


class SavedAnswers(unittest.TestCase):
    """assist_api.py's cache, tested without the internet."""

    def test_saved_answer_is_reused_and_offline_never_downloads(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(assist_api, "CACHE_DIR", Path(folder)):
            client = AssistClient(offline=True)
            with self.assertRaises(AssistError):
                client.institutions()            # nothing saved yet
            client._write_cache("institutions", [{"id": 1}])
            self.assertEqual(client.institutions(), [{"id": 1}])

    def test_partner_years(self):
        client = AssistClient(offline=True)
        with mock.patch.object(client, "_get", return_value=load("dvc_partner_years.json")):
            years = client.partner_years(114)
        self.assertIn(77, years[79])             # Berkeley has 2026-2027


class FakeAssist:
    """Stands in for assist.org during the whole-program tests."""

    AGREEMENTS = ("dvc_to_ucb_eecs", "dvc_to_ucla_cs", "dvc_to_ucsd_cs", "dvc_to_ucd_cse")
    MAJORS = {79: "ucb", 117: "ucla", 7: "ucsd", 89: "ucd"}

    def __init__(self, **_options):
        pass

    def institutions(self):
        return INSTITUTIONS

    def academic_years(self):
        return load("academic_years.json")

    def partner_years(self, sending_id):
        return {entry["institutionParentId"]: sorted(entry["receivingYearIds"])
                for entry in load("dvc_partner_years.json")}

    def list_majors(self, year_id, sending_id, receiving_id):
        if year_id != 77 or receiving_id not in self.MAJORS:
            return []
        return load(f"dvc_majors_{self.MAJORS[receiving_id]}.json")["reports"]

    def get_agreement(self, key):
        for name in self.AGREEMENTS:
            saved = load(f"{name}.json")
            if saved["key"] == key:
                return saved["result"]
        raise AssistError(f"ASSIST has no agreement for key {key}")


def run_program(*arguments):
    """Run transfer_plan.py with these arguments; return (exit code, output, messages)."""
    output, messages = io.StringIO(), io.StringIO()
    with mock.patch.object(transfer_plan, "AssistClient", FakeAssist), \
            mock.patch.object(transfer_plan, "interactive", lambda: False), \
            contextlib.redirect_stdout(output), contextlib.redirect_stderr(messages):
        code = transfer_plan.main(list(arguments))
    return code, output.getvalue(), messages.getvalue()


class WholeProgram(unittest.TestCase):
    TARGETS = ("--from", "DVC", "--to", "UC Berkeley", "EECS", "--to", "UCLA", "Computer Science",
               "--to", "UC San Diego", "Computer Science")

    def test_the_main_example(self):
        code, output, messages = run_program(*self.TARGETS)
        self.assertEqual(code, 0, messages)
        self.assertIn("TRANSFER PLAN   from Diablo Valley College", output)
        self.assertIn("Electrical Engineering & Computer Sciences, B.S.  (2026-2027)", output)
        self.assertIn("CSE: Computer Science B.S.  (2026-2027)", output)
        self.assertIn("MATH 194 AND MATH 294  (take both)", output)

    def test_json_export(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "plan.json"
            code, _, messages = run_program(*self.TARGETS, "--json", str(path))
            self.assertEqual(code, 0, messages)
            data = json.loads(path.read_text())
        self.assertEqual([t["tag"] for t in data["targets"]], ["UCB", "UCLA", "UCSD"])
        first = data["cards"][0]
        self.assertEqual(first["options"], [["MATH 192"]])
        self.assertEqual(first["tags"], ["UCB", "UCLA", "UCSD"])
        self.assertEqual(first["kind"], "course")
        self.assertEqual(data["courses"]["MATH 192"]["units"], "5")

    def test_listing_majors(self):
        code, output, _ = run_program("--from", "DVC", "--majors", "UCLA")
        self.assertEqual(code, 0)
        self.assertIn("Computer Science/B.S.", output)

    def test_unknown_school_gives_a_helpful_message(self):
        code, output, messages = run_program("--from", "DVC", "--to", "Hogwarts", "Potions")
        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn('No university matches "Hogwarts"', messages)

    def test_ambiguous_major_lists_the_candidates(self):
        code, _, messages = run_program("--from", "DVC", "--to", "UCLA", "engineering")
        self.assertEqual(code, 1)
        self.assertIn("matches more than one major", messages)
        self.assertIn("Computer Science and Engineering/B.S.", messages)

    def test_year_that_does_not_exist(self):
        code, _, messages = run_program("--from", "DVC", "--year", "1950", "--to", "UCLA", "Computer Science")
        self.assertEqual(code, 1)
        self.assertIn("ASSIST has no 1950-1951 agreements", messages)

    def test_answering_questions_instead_of_typing_options(self):
        # Running with no options asks questions. Here the "typing" is faked:
        # college, university, major, (blank line = done). "Computer" matches
        # several UCLA majors, so the program asks which one; we answer "2".
        typed = iter(["dvc", "UCLA", "computer", ""])
        which_one = []

        def fake_input(prompt=""):
            if prompt.startswith("Which one?"):
                which_one.append(prompt)
                return "2"
            return next(typed)

        output, messages = io.StringIO(), io.StringIO()
        with mock.patch.object(transfer_plan, "AssistClient", FakeAssist), \
                mock.patch.object(transfer_plan, "interactive", lambda: True), \
                mock.patch("builtins.input", fake_input), \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(messages):
            code = transfer_plan.main([])
        self.assertEqual(code, 0, messages.getvalue())
        self.assertEqual(len(which_one), 1)
        self.assertIn("TRANSFER PLAN   from Diablo Valley College", output.getvalue())
        self.assertIn("To run this again without the questions", messages.getvalue())

    def test_missing_college(self):
        code, _, messages = run_program("--to", "UCLA", "Computer Science")
        self.assertEqual(code, 1)
        self.assertIn("which community college", messages)


if __name__ == "__main__":
    unittest.main()
