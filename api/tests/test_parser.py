"""
Tests for agreement_parser.py: do we read an ASSIST agreement correctly?

The expected answers were checked by hand against the agreement pages on
assist.org (and against the screenshots this project started from).
"""

import json
import unittest

import helpers
from helpers import by_label, real_agreement

from agreement_parser import _all_of, _n_of, _signal, _tidy, parse_agreement


REAL_AGREEMENTS = ("dvc_to_ucb_eecs", "dvc_to_ucd_cse", "dvc_to_ucla_cs", "dvc_to_ucsd_cs")


class RequirementIds(unittest.TestCase):
    def test_ids_are_unique_across_the_real_agreements(self):
        ids = [r.id for name in REAL_AGREEMENTS for r in real_agreement(name).requirements]
        self.assertTrue(all(ids))
        self.assertEqual(len(ids), len(set(ids)))

    def test_ids_do_not_depend_on_the_year_or_the_college_courses(self):
        saved = helpers.load("dvc_to_ucd_cse.json")
        before = [r.id for r in parse_agreement(saved["result"], saved["key"]).requirements]
        changed = json.loads(json.dumps(saved["result"]))
        changed["academicYear"] = {"id": 78, "code": "2027-2028"}
        changed["articulations"] = []
        after = parse_agreement(changed, "another-key").requirements
        self.assertEqual([r.id for r in after], before)
        self.assertTrue(all(r.options == [] for r in after))

    def test_two_identical_requirements_still_get_different_ids(self):
        saved = helpers.load("dvc_to_ucb_eecs.json")
        doubled = json.loads(json.dumps(saved["result"]))
        assets = doubled["templateAssets"]
        assets = json.loads(assets) if isinstance(assets, str) else assets
        doubled["templateAssets"] = assets + assets
        ids = [r.id for r in parse_agreement(doubled).requirements]
        self.assertEqual(len(ids), 30)
        self.assertEqual(len(set(ids)), 30)


class CourseSubjects(unittest.TestCase):
    def test_every_course_carries_the_name_assist_gives_its_subject(self):
        courses = real_agreement("dvc_to_ucb_eecs").courses
        self.assertEqual(courses["MATH 192"].subject, "Mathematics")
        self.assertEqual(courses["PHILO 130"].subject, "Philosophy")
        for name in REAL_AGREEMENTS:
            self.assertTrue(all(c.subject for c in real_agreement(name).courses.values()), name)


class BerkeleyEECS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agreement = real_agreement("dvc_to_ucb_eecs")
        cls.need = by_label(cls.agreement)

    def test_who_and_what(self):
        a = self.agreement
        self.assertEqual(a.school, "University of California, Berkeley")
        self.assertEqual(a.school_code, "UCB")
        self.assertEqual(a.college, "Diablo Valley College")
        self.assertEqual(a.major, "Electrical Engineering & Computer Sciences, B.S.")
        self.assertEqual(a.year, "2026-2027")
        self.assertIn("assist.org/transfer/results", a.url)

    def test_one_course_for_one_course(self):
        self.assertEqual(self.need["MATH 51"].options, [["MATH 192"]])
        self.assertEqual(self.need["PHYSICS 7B"].options, [["PHYS 230"]])

    def test_and_on_the_college_side(self):
        # Berkeley MATH 54 needs BOTH DVC courses.
        requirement = self.need["MATH 54"]
        self.assertEqual(requirement.options, [["MATH 194", "MATH 294"]])
        self.assertEqual(requirement.rows[0].sending, "MATH 194 AND MATH 294")

    def test_or_on_the_college_side(self):
        requirement = self.need["Courses that satisfy Reading & Composition A"]
        self.assertEqual(requirement.rows[0].sending, "ENGL C1000 OR ENGL C1000E OR ENGL 122AL")
        self.assertEqual(requirement.options, [["ENGL 122AL"], ["ENGL C1000"], ["ENGL C1000E"]])
        self.assertEqual(len(self.need["Courses that satisfy Reading & Composition B"].options), 12)

    def test_or_between_a_course_and_an_and_pair(self):
        requirement = self.need["COMPSCI 61A"]
        self.assertEqual(requirement.rows[0].sending, "COMSC 140 OR (COMSC 240 AND MATH 192)")
        self.assertEqual(requirement.options, [["COMSC 140"], ["COMSC 240", "MATH 192"]])
        self.assertTrue(any("additional university course" in note for note in requirement.rows[0].notes))

    def test_complete_one_from_the_following(self):
        requirement = self.need["Complete 1 course from the following"]
        self.assertEqual(requirement.kind, "choose")
        self.assertEqual(len(requirement.rows), 10)
        # University side keeps its AND ("BIOLOGY 1A AND BIOLOGY 1AL" <- BIOL 130).
        rows = {row.receiving: row.sending for row in requirement.rows}
        self.assertEqual(rows["BIOLOGY 1A AND BIOLOGY 1AL"], "BIOL 130")
        self.assertEqual(rows["MCELLBI 32 AND MCELLBI 32L"], "BIOL 120 OR BIOL 140")
        self.assertEqual(rows["ASTRON 7A"], "No Course Articulated")
        # Any ONE of these DVC courses does it.
        self.assertEqual(
            requirement.options,
            [["BIOL 120"], ["BIOL 130"], ["BIOL 131"], ["BIOL 140"], ["CHEM 120"],
             ["CHEM 121"], ["CHEM 226"], ["CHEM 227"], ["PHYS 231"]],
        )

    def test_not_offered_at_the_college(self):
        self.assertEqual(self.need["EL ENG 66"].options, [])
        self.assertEqual(self.need["EL ENG 66"].rows[0].sending, "No Course Articulated")
        self.assertEqual(
            self.need["COMPSCI 70"].rows[0].sending,
            "This course must be taken at the university after transfer",
        )

    def test_required_versus_recommended(self):
        levels = {label: requirement.level for label, requirement in self.need.items()}
        for label in ("MATH 51", "MATH 54", "PHYSICS 7A", "Complete 1 course from the following",
                      "Courses that satisfy Reading & Composition A"):
            self.assertEqual(levels[label], "required", label)
        for label in ("COMPSCI 61A", "COMPSCI 61B", "COMPSCI 61C", "COMPSCI 70", "EL ENG 64", "EL ENG 66"):
            self.assertEqual(levels[label], "recommended", label)
        self.assertEqual(self.need["COMPSCI 61B"].level_reason, "STRONGLY RECOMMENDED COURSES")

    def test_college_course_details_are_kept(self):
        course = self.agreement.courses["MATH 192"]
        self.assertEqual(course.title, "Analytic Geometry and Calculus I")
        self.assertEqual(course.units, "5")


class UCLAComputerScience(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agreement = real_agreement("dvc_to_ucla_cs")
        cls.need = by_label(cls.agreement)

    def test_series_on_the_university_side(self):
        label = "PHYSICS 1A AND PHYSICS 1B AND PHYSICS 1C AND PHYSICS 4AL AND PHYSICS 4BL"
        self.assertEqual(self.need[label].options, [["PHYS 130", "PHYS 230", "PHYS 231"]])

    def test_one_course_from_a_and_b_means_one_from_each(self):
        # "Complete 1 course from A and B" where A and B have one row each.
        self.assertEqual(self.need["ENGCOMP 3"].kind, "course")
        self.assertEqual(self.need["ENGCOMP 3"].options, [["ENGL 122AL"], ["ENGL C1000"], ["ENGL C1000E"]])
        self.assertEqual(len(self.need["English composition courses"].options), 9)

    def test_one_course_from_a_section_with_two_rows(self):
        requirement = self.need["Complete 1 course from A"]
        self.assertEqual(requirement.kind, "choose")
        self.assertEqual(requirement.options, [["COMSC 110"], ["COMSC 165"], ["COMSC 200"]])

    def test_two_university_courses_can_share_one_college_course(self):
        self.assertEqual(self.need["MATH 32A"].options, [["MATH 292"]])
        self.assertEqual(self.need["MATH 32B"].options, [["MATH 292"]])


class UCSDComputerScience(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.need = by_label(real_agreement("dvc_to_ucsd_cs"))

    def test_groups_without_any_instruction_are_all_needed(self):
        self.assertEqual(self.need["MATH 20A"].options, [["MATH 192"]])
        self.assertEqual(self.need["CSE 12"].options, [["COMSC 200", "COMSC 210"]])

    def test_and_pair_or_single_course(self):
        self.assertEqual(self.need["CSE 11"].rows[0].sending, "(COMSC 171 AND COMSC 255) OR COMSC 200")
        self.assertEqual(self.need["CSE 11"].options, [["COMSC 200"], ["COMSC 171", "COMSC 255"]])

    def test_select_one_from_the_following(self):
        requirement = self.need["Select 1 course from the following"]
        self.assertEqual(len(requirement.rows), 9)
        # "CHEM 120 AND CHEM 121" is dropped: CHEM 120 alone already counts.
        self.assertEqual(
            requirement.options,
            [["CHEM 120"], ["PHYS 130"], ["PHYS 230"], ["BIOL 130", "BIOL 131"]],
        )


class DavisCSE(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agreement = real_agreement("dvc_to_ucd_cse")
        cls.need = by_label(cls.agreement)

    def test_complete_a_b_or_c(self):
        # Only section C can be finished at DVC (ECS 036A + 036B + 036C).
        requirement = self.need["Complete A, B, or C"]
        self.assertEqual(requirement.kind, "choose")
        self.assertEqual(len(requirement.sections), 3)
        self.assertEqual(
            requirement.options,
            [["COMSC 110", "COMSC 200", "COMSC 210"], ["COMSC 165", "COMSC 200", "COMSC 210"],
             ["COMSC 200", "COMSC 210", "COMSC 255"], ["COMSC 200", "COMSC 210", "ENGIN 135"]],
        )

    def test_required_for_admission_label(self):
        self.assertEqual(self.need["ENG 017"].level, "required")
        self.assertEqual(self.need["ENG 017"].level_reason, "Required for admission")

    def test_the_users_own_saved_file_parses_the_same(self):
        # UCD_agreement.json is the file saved by hand from the browser.
        path = helpers.ROOT / "UCD_agreement.json"
        if not path.exists():
            self.skipTest("UCD_agreement.json is not in the folder")
        by_hand = parse_agreement(json.loads(path.read_text())["result"])
        self.assertEqual(by_hand.major, self.agreement.major)
        self.assertEqual(
            [(r.label, r.options) for r in by_hand.requirements],
            [(r.label, r.options) for r in self.agreement.requirements],
        )


class Wording(unittest.TestCase):
    """Deciding required vs recommended from ASSIST's wording."""

    def test_signals(self):
        self.assertEqual(_signal("STRONGLY RECOMMENDED COURSES"), "recommended")
        self.assertEqual(_signal("Recommended; Not required for admission"), "recommended")
        self.assertEqual(_signal("Not required for the major"), "recommended")
        self.assertEqual(_signal("Required for admission"), "required")
        self.assertEqual(_signal("MAJOR PREPARATION COURSES REQUIRED FOR TRANSFER"), "required")
        # These say nothing about whether the COURSE is required:
        self.assertIsNone(_signal("Minimum grade required: C"))
        self.assertIsNone(_signal("Placement exam required"))
        self.assertIsNone(_signal("LOWER DIVISION MAJOR REQUIREMENTS"))
        self.assertIsNone(_signal("Not recommended for majors"))


class OptionArithmetic(unittest.TestCase):
    def test_tidy_removes_duplicates_and_bigger_versions(self):
        self.assertEqual(_tidy([["B"], ["A"], ["A"], ["A", "C"]]), [["A"], ["B"]])

    def test_all_of(self):
        self.assertEqual(_all_of([[["A"]], [["B"], ["C"]]]), [["A", "B"], ["A", "C"]])
        self.assertEqual(_all_of([[["A"]], []]), [], "one impossible part makes it all impossible")

    def test_n_of(self):
        rows = [[["A"]], [["B"]], [], [["C"]]]
        self.assertEqual(_n_of(rows, 1), [["A"], ["B"], ["C"]])
        self.assertEqual(_n_of(rows, 2), [["A", "B"], ["A", "C"], ["B", "C"]])
        self.assertEqual(_n_of(rows, 4), [], "cannot pick 4 when only 3 rows have courses")


def made_up_agreement(group):
    """The smallest thing that looks like an ASSIST agreement, with one group."""
    def course(prefix, number):
        return {"prefix": prefix, "courseNumber": number, "courseTitle": f"{prefix} {number}",
                "minUnits": 3, "maxUnits": 3}

    cells, articulations = [], []
    for index, (university, college) in enumerate(group["rows"]):
        cells.append({"position": index, "cells": [
            {"id": f"cell{index}", "type": "Course", "position": 0, "course": course(*university.split())}
        ]})
        if college:
            articulations.append({"templateCellId": f"cell{index}", "articulation": {
                "type": "Course",
                "sendingArticulation": {"items": [{
                    "type": "CourseGroup", "position": 0, "courseConjunction": "And",
                    "items": [dict(course(*college.split()), type="Course", position=0)],
                }], "courseGroupConjunctions": []},
            }})
    assets = [
        {"type": "RequirementTitle", "position": 0, "content": group.get("title", "MAJOR REQUIREMENTS")},
        {"type": "RequirementGroup", "position": 1, "instruction": group.get("instruction"),
         "sections": [{"type": "Section", "position": 0, "rows": cells,
                       "advisements": group.get("advisements", [])}]},
    ]
    return {
        "name": "Made-up Major",
        "receivingInstitution": json.dumps({"id": 1, "code": "MADEUP", "names": [{"name": "Made-up U"}]}),
        "sendingInstitution": json.dumps({"id": 2, "names": [{"name": "Made-up College"}]}),
        "academicYear": json.dumps({"id": 77, "code": "2026-2027"}),
        "templateAssets": json.dumps(assets),
        "articulations": json.dumps(articulations),
    }


class Instructions(unittest.TestCase):
    """Instructions we interpret, and ones we deliberately do not."""

    ROWS = [("UNI 1", "CC 1"), ("UNI 2", "CC 2"), ("UNI 3", None)]

    def parse(self, **group):
        return parse_agreement(made_up_agreement(dict(group, rows=self.ROWS))).requirements

    def test_no_instruction_means_everything(self):
        requirements = self.parse()
        self.assertEqual([r.label for r in requirements], ["UNI 1", "UNI 2", "UNI 3"])
        self.assertEqual([r.options for r in requirements], [[["CC 1"]], [["CC 2"]], []])

    def test_two_courses_from_the_following(self):
        (requirement,) = self.parse(advisements=[
            {"type": "NFollowing", "amount": 2, "amountUnitType": "Course", "position": 0}
        ])
        self.assertEqual(requirement.instruction, "Complete 2 courses from the following")
        self.assertEqual(requirement.options, [["CC 1", "CC 2"]])

    def test_units_are_not_guessed_at(self):
        (requirement,) = self.parse(advisements=[
            {"type": "NFromUnits", "amount": 8, "amountUnitType": "Unit", "position": 0}
        ])
        self.assertEqual(requirement.kind, "review")
        self.assertEqual(requirement.instruction, "Complete 8.00 units from this section")
        self.assertEqual(requirement.options, [])
        self.assertEqual(len(requirement.rows), 3, "the rows are kept so they can still be shown")

    def test_sequences_are_not_guessed_at(self):
        # "Complete 1 sequence" - but which rows form a sequence? ASSIST does
        # not say, so this must go to the "check yourself" pile, not be
        # simplified to "any one row".
        (requirement,) = self.parse(advisements=[
            {"type": "NFollowing", "amount": 1, "amountUnitType": "Sequence", "position": 0}
        ])
        self.assertEqual(requirement.kind, "review")
        self.assertEqual(requirement.instruction, "Complete 1 sequence from the following")
        self.assertIn("sequence", requirement.review_reason)

    def test_up_to_is_not_guessed_at(self):
        (requirement,) = self.parse(instruction={
            "type": "NFromArea", "amount": 2, "amountUnitType": "Course", "amountQuantifier": "UpTo",
        })
        self.assertEqual(requirement.kind, "review")

    def test_recommended_heading(self):
        requirements = self.parse(title="RECOMMENDED COURSES")
        self.assertEqual({r.level for r in requirements}, {"recommended"})


class SequencesInRealAgreements(unittest.TestCase):
    """Real examples of 'sequence' wording, from the saved agreements."""

    def test_berkeley_physics_sequence_is_left_for_the_student(self):
        # UC Berkeley Molecular Environmental Biology says "Select 1 sequence
        # from the following": PHYSICS 8A, 8B, 7A, 7B. One row is NOT enough.
        cache = helpers.ROOT / ".cache"
        for file in sorted(cache.glob("*.json")) if cache.exists() else []:
            saved = json.loads(file.read_text(encoding="utf-8"))
            answer = saved.get("answer")
            if isinstance(answer, dict) and (answer.get("result") or {}).get("name") == "Molecular Environmental Biology, B.S.":
                agreement = parse_agreement(answer["result"])
                found = [r for r in agreement.requirements if r.instruction == "Select 1 sequence from the following"]
                self.assertEqual([r.kind for r in found], ["review"])
                return
        self.skipTest("that agreement is not in .cache")


class EverySavedAgreement(unittest.TestCase):
    """Every agreement downloaded so far must parse without crashing."""

    def test_all_saved_agreements_parse(self):
        cache = helpers.ROOT / ".cache"
        files = sorted(cache.glob("*.json")) if cache.exists() else []
        parsed = 0
        for file in files:
            saved = json.loads(file.read_text(encoding="utf-8"))
            question = saved.get("question", "")
            if not question.startswith("articulation/Agreements"):
                continue
            agreement = parse_agreement(saved["answer"]["result"], question.split("Key=")[1])
            json.dumps(agreement.to_dict())
            for requirement in agreement.requirements:
                self.assertIn(requirement.kind, ("course", "choose", "review"))
                self.assertIn(requirement.level, ("required", "recommended"))
                if requirement.kind == "review":
                    self.assertTrue(requirement.review_reason)
                    self.assertEqual(requirement.options, [])
            parsed += 1
        if not parsed:
            self.skipTest("no saved agreements in .cache yet")


if __name__ == "__main__":
    unittest.main()
