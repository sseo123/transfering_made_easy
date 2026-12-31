"""
The website's tests run on real plans saved in web/src/features/plan/fixtures.
This checks that those copies still match what the planner produces.

If the planner's output changes on purpose, write them again:

    python3 tests/test_web_fixtures.py
"""

import json
import unittest

from helpers import ROOT, real_agreement

from merger import build_plan

FOLDER = ROOT.parent / "web" / "src" / "features" / "plan" / "fixtures"
PLANS = {
    "ucb": ["dvc_to_ucb_eecs"],
    "ucb-ucd": ["dvc_to_ucb_eecs", "dvc_to_ucd_cse"],
    "ucb-ucla-ucsd": ["dvc_to_ucb_eecs", "dvc_to_ucla_cs", "dvc_to_ucsd_cs"],
    "ucb-ucla-ucsd-ucd": ["dvc_to_ucb_eecs", "dvc_to_ucla_cs", "dvc_to_ucsd_cs", "dvc_to_ucd_cse"],
}


def plan_text(names):
    plan = build_plan([real_agreement(name) for name in names]).to_dict()
    return json.dumps(plan, separators=(",", ":")) + "\n"


class WebFixtures(unittest.TestCase):
    def test_saved_plans_match_the_planner(self):
        for name, agreements in PLANS.items():
            saved = (FOLDER / f"{name}.json").read_text(encoding="utf-8")
            self.assertTrue(
                saved == plan_text(agreements),
                f"{name}.json is out of date. Run: python3 tests/test_web_fixtures.py",
            )


if __name__ == "__main__":
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name, agreements in PLANS.items():
        (FOLDER / f"{name}.json").write_text(plan_text(agreements), encoding="utf-8")
        print(f"wrote {name}.json")
