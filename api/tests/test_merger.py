"""
Tests for merger.py: are the universities combined the way Shawn asked?

Each test in MergeRules is one of the agreed rules, tried on a tiny made-up
example. RealPlan then checks the real DVC -> Berkeley / UCLA / UCSD plan.
"""

import json
import unittest

from helpers import need, real_agreement, school

from merger import build_plan, summarize


def cards_as_text(plan):
    """[('A', ['UCB', 'UCLA'], 'required'), ...] - easy to compare in tests."""
    return [
        (" | ".join(" + ".join(option) for option in card.options), card.tags, card.level)
        for card in plan.cards
    ]


class MergeRules(unittest.TestCase):
    def test_same_course_at_two_universities_becomes_one_card(self):
        # "ucla and ucsd can require calc 2 ... combine them into one"
        plan = build_plan([
            school("UCLA", [need("MATH 31B", [["CALC 2"]])]),
            school("UCSD", [need("MATH 20B", [["CALC 2"]])]),
        ])
        self.assertEqual(cards_as_text(plan), [("CALC 2", ["UCLA", "UCSD"], "required")])
        self.assertEqual([m.label for m in plan.cards[0].members], ["MATH 31B", "MATH 20B"])

    def test_a_or_b_meets_only_a_gives_a(self):
        # "if berkeley accepts a or b and ucsd only accepts A, do a"
        plan = build_plan([
            school("UCB", [need("X", [["A"], ["B"]])]),
            school("UCSD", [need("Y", [["A"]])]),
        ])
        self.assertEqual(cards_as_text(plan), [("A", ["UCB", "UCSD"], "required")])
        # Berkeley's full list is still on the card for the detailed view.
        berkeley = [m for m in plan.cards[0].members if m.tag == "UCB"][0]
        self.assertEqual(berkeley.options, [["A"], ["B"]])

    def test_overlapping_or_lists_keep_what_both_accept(self):
        plan = build_plan([
            school("UCB", [need("X", [["A"], ["B"], ["C"]])]),
            school("UCLA", [need("Y", [["B"], ["C"], ["D"]])]),
        ])
        self.assertEqual(cards_as_text(plan), [("B | C", ["UCB", "UCLA"], "required")])
        self.assertEqual(plan.cards[0].kind, "choice")

    def test_nothing_in_common_stays_separate(self):
        plan = build_plan([
            school("UCB", [need("X", [["A"], ["B"]])]),
            school("UCSD", [need("Y", [["C"]])]),
        ])
        self.assertEqual(
            cards_as_text(plan),
            [("A | B", ["UCB"], "required"), ("C", ["UCSD"], "required")],
        )

    def test_and_stays_an_and_and_names_who_wants_it(self):
        # "if UC berkeley requires calc 1 AND calc 2, but ucla just requires
        #  calc 1, then calc 2, display it as an AND and show that it's berkeley"
        plan = build_plan([
            school("UCB", [need("MATH 54", [["CALC 1", "CALC 2"]])]),
            school("UCLA", [need("MATH 31A", [["CALC 1"]]), need("MATH 31B", [["CALC 2"]])]),
        ])
        self.assertEqual(
            cards_as_text(plan),
            [("CALC 1 + CALC 2", ["UCB"], "required"),
             ("CALC 1", ["UCLA"], "required"),
             ("CALC 2", ["UCLA"], "required")],
        )
        and_card = plan.cards[0]
        self.assertEqual(and_card.kind, "and")
        # ...and the AND card points at the cards where each course also appears.
        self.assertEqual(and_card.overlaps, {"CALC 1": [2], "CALC 2": [3]})
        self.assertEqual(plan.cards[1].overlaps, {"CALC 1": [1]})

    def test_required_somewhere_beats_recommended_elsewhere(self):
        # "if a course is required by one university and strongly required by
        #  another, put it in required"
        plan = build_plan([
            school("UCB", [need("61B", [["DATA STRUCTURES"]], level="recommended")]),
            school("UCLA", [need("CS 32", [["DATA STRUCTURES"]], level="required")]),
        ])
        self.assertEqual(cards_as_text(plan), [("DATA STRUCTURES", ["UCB", "UCLA"], "required")])
        self.assertEqual([m.level for m in plan.cards[0].members], ["recommended", "required"])

    def test_recommended_everywhere_stays_recommended_and_comes_last(self):
        plan = build_plan([
            school("UCB", [need("R", [["OPTIONAL"]], level="recommended"), need("Q", [["MUST"]])]),
        ])
        self.assertEqual(
            cards_as_text(plan),
            [("MUST", ["UCB"], "required"), ("OPTIONAL", ["UCB"], "recommended")],
        )

    def test_one_university_two_different_lists_are_never_merged(self):
        # One course must not silently count for two different requirements
        # at the SAME university.
        plan = build_plan([
            school("UCB", [need("English A", [["E1"], ["E2"]]), need("English B", [["E2"], ["E3"]])]),
        ])
        self.assertEqual(len(plan.cards), 2)

    def test_one_university_two_requirements_same_course_share_a_card(self):
        # UCLA MATH 32A and MATH 32B are both DVC MATH 292.
        plan = build_plan([
            school("UCLA", [need("MATH 32A", [["CALC 3"]]), need("MATH 32B", [["CALC 3"]])]),
        ])
        self.assertEqual(cards_as_text(plan), [("CALC 3", ["UCLA"], "required")])
        self.assertEqual(len(plan.cards[0].members), 2)

    def test_a_flexible_list_joins_a_course_someone_strictly_needs(self):
        # UCSD: "pick 1 of PHYS/CHEM"; Berkeley strictly needs PHYS -> take PHYS.
        plan = build_plan([
            school("UCSD", [need("Science", [["CHEM"], ["PHYS"]], kind="choose")]),
            school("UCB", [need("PHYSICS 7A", [["PHYS"]])]),
        ])
        self.assertEqual(cards_as_text(plan), [("PHYS", ["UCSD", "UCB"], "required")])

    def test_an_option_you_are_taking_anyway_is_flagged(self):
        plan = build_plan([
            school("UCB", [need("Science", [["CHEM"], ["PHYS C"]], kind="choose")]),
            school("UCLA", [need("Physics series", [["PHYS A", "PHYS C"]])]),
        ])
        choice = [card for card in plan.cards if card.kind == "choice"][0]
        self.assertEqual(choice.options, [["CHEM"], ["PHYS C"]])
        self.assertEqual(choice.covered, [False, True])

    def test_not_offered_and_unreadable_requirements_are_kept_aside(self):
        plan = build_plan([
            school("UCB", [
                need("CS 70", []),
                need("Units", [], kind="review", review_reason="counts units"),
                need("MATH 1A", [["CALC 1"]]),
            ]),
        ])
        self.assertEqual(len(plan.cards), 1)
        self.assertEqual([m.label for m in plan.unavailable], ["CS 70"])
        self.assertEqual([m.label for m in plan.review], ["Units"])

    def test_two_majors_at_one_university_get_different_tags(self):
        plan = build_plan([
            school("UCB", [need("X", [["A"]])], major="Computer Science, B.A."),
            school("UCB", [need("Y", [["A"]])], major="Data Science, B.A."),
        ])
        tags = [target.tag for target in plan.targets]
        self.assertEqual(tags, ["UCB: Computer Science", "UCB: Data Science"])
        self.assertEqual(plan.cards[0].tags, tags)


class RealPlan(unittest.TestCase):
    """DVC -> Berkeley EECS + UCLA Computer Science + UCSD Computer Science."""

    @classmethod
    def setUpClass(cls):
        cls.agreements = [
            real_agreement("dvc_to_ucb_eecs"),
            real_agreement("dvc_to_ucla_cs"),
            real_agreement("dvc_to_ucsd_cs"),
        ]
        cls.plan = build_plan(cls.agreements)
        cls.cards = {
            " | ".join(" + ".join(option) for option in card.options): card
            for card in cls.plan.cards
        }

    def test_tags(self):
        self.assertEqual([t.tag for t in self.plan.targets], ["UCB", "UCLA", "UCSD"])

    def test_calculus_is_shared_by_all_three(self):
        for course in ("MATH 192", "MATH 193", "MATH 292"):
            self.assertEqual(self.cards[course].tags, ["UCB", "UCLA", "UCSD"], course)
            self.assertEqual(self.cards[course].level, "required")
        labels = [m.label for m in self.cards["MATH 292"].members]
        self.assertEqual(labels, ["MATH 53", "MATH 32A", "MATH 32B", "MATH 20C"])

    def test_berkeley_linear_algebra_and_differential_equations_is_an_and(self):
        card = self.cards["MATH 194 + MATH 294"]
        self.assertEqual((card.kind, card.tags), ("and", ["UCB"]))
        self.assertEqual(self.cards["MATH 194"].tags, ["UCLA", "UCSD"])
        self.assertEqual(self.cards["MATH 294"].tags, ["UCLA"])
        self.assertEqual(
            card.overlaps,
            {"MATH 194": [self.cards["MATH 194"].number], "MATH 294": [self.cards["MATH 294"].number]},
        )

    def test_english_composition_is_one_choice_for_berkeley_and_ucla(self):
        card = self.cards["ENGL 122AL | ENGL C1000 | ENGL C1000E"]
        self.assertEqual((card.kind, card.tags), ("choice", ["UCB", "UCLA"]))

    def test_second_english_course_keeps_only_what_both_accept(self):
        card = [c for c in self.plan.cards if any(m.label == "English composition courses" for m in c.members)][0]
        self.assertEqual(card.tags, ["UCB", "UCLA"])
        self.assertEqual(len(card.options), 9)
        berkeley = [m for m in card.members if m.tag == "UCB"][0]
        extra = [o for o in berkeley.options if o not in card.options]
        self.assertEqual(extra, [["ARTHS 191"], ["DANCE 201"], ["KINES 249"]])

    def test_required_at_ucla_beats_recommended_at_berkeley(self):
        card = self.cards["COMSC 210"]
        self.assertEqual(card.level, "required")
        self.assertEqual({m.tag: m.level for m in card.members}, {"UCB": "recommended", "UCLA": "required"})

    def test_programming_choice_is_narrowed_to_the_course_everyone_takes(self):
        # UCLA accepts COMSC 110/165/200; UCSD CSE 11 accepts COMSC 200 (or a
        # pair). COMSC 200 is the one course that works for both.
        self.assertEqual(self.cards["COMSC 200"].tags, ["UCLA", "UCSD"])

    def test_not_offered_list(self):
        missing = {(m.tag, m.label) for m in self.plan.unavailable}
        self.assertEqual(missing, {
            ("UCB", "COMPSCI 70"), ("UCB", "EL ENG 66"), ("UCLA", "COM SCI 35L"),
            ("UCLA", "COM SCI M51A"), ("UCSD", "CSE 29"), ("UCSD", "CSE 21"),
        })

    def test_nothing_is_lost_or_counted_twice(self):
        total = sum(len(agreement.requirements) for agreement in self.agreements)
        placed = (
            sum(len(card.members) for card in self.plan.cards)
            + len(self.plan.unavailable) + len(self.plan.review)
        )
        self.assertEqual(placed, total)

    def test_every_card_really_satisfies_every_university_on_it(self):
        for card in self.plan.cards:
            for option in card.options:
                for member in card.members:
                    self.assertIn(option, member.options, f"card {card.number} / {member.tag} {member.label}")

    def test_required_cards_come_first_and_numbers_run_in_order(self):
        levels = [card.level for card in self.plan.cards]
        self.assertEqual(levels, sorted(levels, key=lambda level: level != "required"))
        self.assertEqual([card.number for card in self.plan.cards], list(range(1, len(self.plan.cards) + 1)))

    def test_summary_numbers(self):
        summary = summarize(self.plan)
        self.assertEqual(summary["required"]["definite_courses"], [
            "COMSC 200", "COMSC 210", "COMSC 260", "MATH 192", "MATH 193", "MATH 194",
            "MATH 195", "MATH 292", "MATH 294", "PHYS 130", "PHYS 230", "PHYS 231",
        ])
        self.assertEqual(summary["required"]["units_low"], 51)
        self.assertEqual(summary["required"]["choices_to_make"], 3)
        self.assertEqual(summary["not_offered"], 6)

    def test_the_plan_can_be_saved_as_json(self):
        data = json.loads(json.dumps(self.plan.to_dict()))
        self.assertEqual(data["college"], "Diablo Valley College")
        self.assertEqual({card["kind"] for card in data["cards"]}, {"course", "and", "choice"})
        self.assertIn("summary", data)


if __name__ == "__main__":
    unittest.main()
