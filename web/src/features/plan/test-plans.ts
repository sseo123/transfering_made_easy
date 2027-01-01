import { readFileSync } from "node:fs";
import type { Card, Course, Member, PlanData } from "@/lib/plan-model";

/** Real planner output for the four saved agreements. api/tests/test_web_fixtures.py writes these. */
export function realPlan(name: "ucb" | "ucb-ucd" | "ucb-ucla-ucsd" | "ucb-ucla-ucsd-ucd"): PlanData {
  return JSON.parse(readFileSync(new URL(`./fixtures/${name}.json`, import.meta.url), "utf8"));
}

export function cardNumbered(plan: PlanData, number: number): Card {
  return plan.cards.find((card) => card.number === number)!;
}

type Need = { id: string; tag?: string; level?: Member["level"]; heading?: string; options: string[][] };

/** A made-up plan: one card per need. Every course is worth 4 units unless `courses` says otherwise. */
export function madeUpPlan(needs: Need[], courses: Record<string, Partial<Course>> = {}): PlanData {
  const cards = needs.map(({ id, tag = "A", level = "required", heading = "", options }, index): Card => {
    const member: Member = {
      id, tag, level, heading, options,
      level_reason: "", kind: "course", label: id, instruction: "", sections: [], notes: [], review_reason: "",
    };
    return {
      number: index + 1, level, options, members: [member], tags: [tag], overlaps: {}, covered: [],
      kind: options.length > 1 ? "choice" : options[0].length > 1 ? "and" : "course",
    };
  });
  const codes = new Set(needs.flatMap((need) => need.options.flat()));
  return {
    targets: [...new Set(cards.flatMap((card) => card.tags))].map((tag) => ({
      tag, school: tag, major: "", year: "", url: "",
    })),
    courses: Object.fromEntries(
      [...codes].map((code) => [code, { code, title: code, units: "4", subject: "Mathematics", ...courses[code] }]),
    ),
    cards,
    college: "",
    unavailable: [],
    review: [],
  };
}
