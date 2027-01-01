"""
Tests for the parts prerequisites will plug into: matching course codes
(course_codes.py) and the source of rules (prerequisite_source.py).
"""

import unittest

from helpers import real_agreement

from course_codes import course_code
from merger import build_plan
from prerequisite_source import NoPrerequisites


class CourseCodes(unittest.TestCase):
    def test_catalog_and_assist_spellings_match(self):
        for text in ("MATH 193", "MATH-193", "math 193", "  MATH   193 ", "MATH\u2013193", "MATH\u00a0193"):
            self.assertEqual(course_code(text), "MATH 193")
        self.assertEqual(course_code("ENGL-C1000E"), "ENGL C1000E")

    def test_different_courses_stay_different(self):
        self.assertNotEqual(course_code("MATH-193"), course_code("ARTHS-193"))
        self.assertNotEqual(course_code("ENGL-C1000"), course_code("ENGL-C1000E"))

    def test_codes_from_assist_are_already_in_this_form(self):
        names = ("dvc_to_ucb_eecs", "dvc_to_ucla_cs", "dvc_to_ucsd_cs", "dvc_to_ucd_cse")
        courses = build_plan([real_agreement(name) for name in names]).to_dict()["courses"]
        self.assertGreater(len(courses), 0)
        for code in courses:
            self.assertEqual(course_code(code), code)


class PrerequisiteSources(unittest.TestCase):
    def test_no_rules_are_known_yet(self):
        rules = NoPrerequisites().rules_for("Diablo Valley College", "2026-2027", ["MATH 193", "PHYS 130"])
        self.assertEqual(rules, [])


if __name__ == "__main__":
    unittest.main()
