import { describe, expect, it } from "vitest";
import type { PlanData } from "@/lib/plan-model";
import { buildCourseList, type Choice, type CourseList, type CourseRow } from "./course-list";
import { selectOption, type Selections } from "./selections";
import { cardNumbered, madeUpPlan, realPlan } from "./test-plans";

const allRows = (list: CourseList) => [...list.groups.flatMap((group) => group.rows), ...list.recommended.rows];
const courseRows = (list: CourseList) => allRows(list).filter((row): row is CourseRow => row.type === "course");
const course = (list: CourseList, code: string) => courseRows(list).find((row) => row.code === code)!;
const choice = (list: CourseList, number: number) => list.choices.find((item) => item.card.number === number)!;
const openRequired = (list: CourseList) =>
  list.choices.filter((item) => item.level === "required" && item.state === "open");
const range = (units: number) => ({ low: units, high: units });

function pick(plan: PlanData, picks: Record<number, number>, from: Selections = {}): Selections {
  return Object.entries(picks).reduce(
    (selections, [number, index]) => selectOption(selections, cardNumbered(plan, Number(number)), index),
    from,
  );
}

function pickFirstOfEveryOpenChoice(plan: PlanData): Selections {
  return openRequired(buildCourseList(plan, {})).reduce(
    (selections: Selections, { card }: Choice) => selectOption(selections, card, 0),
    {},
  );
}

describe("on the saved agreements", () => {
  it.each([
    { name: "ucb", courses: 7, units: 31, open: [7, 8, 9], optional: ["COMSC 210", "COMSC 260", "ENGIN 230"], after: [10, 44] },
    { name: "ucb-ucd", courses: 13, units: 54, open: [7, 8, 12, 13], optional: [], after: [17, 69] },
    { name: "ucb-ucla-ucsd", courses: 12, units: 51, open: [7, 8], optional: ["ENGIN 230"], after: [14, 59] },
    { name: "ucb-ucla-ucsd-ucd", courses: 14, units: 58, open: [7, 8, 19], optional: [], after: [17, 70] },
  ] as const)("$name counts each course once", ({ name, courses, units, open, optional, after }) => {
    const plan = realPlan(name);
    const start = buildCourseList(plan, {});
    expect(start.courseCount).toBe(courses);
    expect(start.units).toEqual(range(units));
    expect(openRequired(start).map((item) => item.card.number)).toEqual(open);
    expect(start.choicesLeft).toBe(open.length);
    expect(start.recommended.rows.flatMap((row) => (row.type === "course" ? [row.code] : []))).toEqual(optional);

    const done = buildCourseList(plan, pickFirstOfEveryOpenChoice(plan));
    expect([done.courseCount, done.units]).toEqual([after[0], range(after[1])]);
    expect(done.choicesLeft).toBe(0);
  });

  it.each(["ucb", "ucb-ucd", "ucb-ucla-ucsd", "ucb-ucla-ucsd-ucd"] as const)(
    "%s stays consistent whichever options are picked",
    (name) => {
      const plan = realPlan(name);
      const choices = plan.cards.filter((card) => card.kind === "choice");
      for (let shift = 0; shift < 12; shift++) {
        const selections = choices.reduce(
          (saved: Selections, card, place) => selectOption(saved, card, (shift + place) % card.options.length),
          {},
        );
        const list = buildCourseList(plan, selections);
        const codes = courseRows(list).map((row) => row.code);
        expect(new Set(codes).size).toBe(codes.length);
        expect(codes.length).toBe(list.courseCount + list.recommended.courseCount);
        expect(list.groups.reduce((sum, group) => sum + group.courseCount, 0)).toBe(list.courseCount);
        expect(list.groups.reduce((sum, group) => sum + group.units.low, 0)).toBeCloseTo(list.units.low);
        expect(courseRows(list).every((row) => row.reasons.length > 0 && row.schools.length > 0)).toBe(true);
        expect(list.choicesLeft).toBe(0);
      }
    },
  );

  it("groups by subject, with open choices beside the courses they are about", () => {
    const list = buildCourseList(realPlan("ucb-ucd"), {});
    expect(list.groups.map((group) => [group.subject, group.courseCount])).toEqual([
      ["Mathematics", 5],
      ["Physics & Engineering", 4],
      ["Computer Science", 3],
      ["English & Communication", 1],
    ]);
    const english = list.groups[3].rows.map((row) => (row.type === "course" ? row.code : row.title));
    expect(english).toEqual(["COMM C1000", "Reading & Composition A", "Reading & Composition B"]);
  });

  it("puts a chosen course under its own subject", () => {
    const plan = realPlan("ucb");
    const index = cardNumbered(plan, 8).options.findIndex((option) => option[0] === "ARTHS 191");
    const list = buildCourseList(plan, pick(plan, { 8: index }));
    const arts = list.groups.find((group) => group.subject === "Arts & Humanities")!;
    expect(arts.rows).toMatchObject([{ code: "ARTHS 191", reasons: [{ kind: "chosen" }] }]);
  });

  it("explains a course that also completes a choice, and credits both schools", () => {
    const list = buildCourseList(realPlan("ucb-ucd"), {});
    const chemistry = choice(list, 9);
    expect(chemistry.state).toBe("covered");
    expect(course(list, "PHYS 231")).toMatchObject({
      schools: [{ tag: "UCB", level: "required" }, { tag: "UCD", level: "required" }],
      reasons: [{ kind: "required" }, { kind: "covers", choiceId: chemistry.id }],
    });
  });

  it("warns when one course completes two requirements at the same school", () => {
    expect(buildCourseList(realPlan("ucb-ucd"), {}).sharedUses).toEqual([
      { tag: "UCD", code: "PHYS 231", requirements: ["Chemistry", "PHY 009B"] },
    ]);
    expect(buildCourseList(realPlan("ucb-ucla-ucsd"), {}).sharedUses).toEqual([]);
  });
});

describe("required and recommended", () => {
  it("lists a course once, as required, when schools disagree", () => {
    const list = buildCourseList(realPlan("ucb-ucd"), {});
    expect(course(list, "COMSC 210").schools).toEqual([
      { tag: "UCB", level: "recommended" },
      { tag: "UCD", level: "required" },
    ]);
    expect(list.recommended.courseCount).toBe(0);
  });

  it("never lets a recommended course complete a required choice", () => {
    const plan = madeUpPlan([
      { id: "either", options: [["M 1"], ["M 2"]] },
      { id: "extra", level: "recommended", options: [["M 1"]] },
    ]);
    const list = buildCourseList(plan, {});
    expect(choice(list, 1).state).toBe("open");
    expect(list.courseCount).toBe(0);
    expect(list.recommended.courseCount).toBe(1);
  });

  it("moves a recommended course into the total once it is chosen for a requirement", () => {
    const plan = madeUpPlan([
      { id: "either", options: [["M 1"], ["M 2"]] },
      { id: "extra", level: "recommended", options: [["M 1"]] },
    ]);
    const list = buildCourseList(plan, pick(plan, { 1: 0 }));
    expect(list.courseCount).toBe(1);
    expect(list.recommended.courseCount).toBe(0);
    expect(course(list, "M 1").reasons).toMatchObject([{ kind: "recommended" }, { kind: "chosen" }]);
  });

  it("does not count a recommended choice as left to make", () => {
    const plan = madeUpPlan([
      { id: "base", options: [["M 1"]] },
      { id: "extra", level: "recommended", options: [["M 2"], ["M 3"]] },
    ]);
    const list = buildCourseList(plan, {});
    expect(list.choicesLeft).toBe(0);
    expect(list.recommended.rows).toMatchObject([{ type: "choice", state: "open" }]);
  });
});

describe("choices", () => {
  it("lists courses found in every option before anything is chosen", () => {
    const plan = madeUpPlan([{ id: "set", options: [["M 1", "M 2"], ["M 1", "M 3"]] }]);
    const list = buildCourseList(plan, {});
    expect(list.courseCount).toBe(1);
    expect(course(list, "M 1").reasons).toEqual([{ kind: "required" }]);
    expect(choice(list, 1).options.map((option) => option.newCourses)).toEqual([["M 2"], ["M 3"]]);
  });

  it("shows what each option would add, ignoring the current pick", () => {
    const plan = madeUpPlan([
      { id: "base", options: [["M 1"]] },
      { id: "pair", options: [["M 2", "M 3"], ["M 1", "M 4"]] },
    ]);
    for (const selections of [{}, pick(plan, { 2: 0 }), pick(plan, { 2: 1 })]) {
      expect(choice(buildCourseList(plan, selections), 2).options).toEqual([
        { codes: ["M 2", "M 3"], newCourses: ["M 2", "M 3"], newUnits: range(8), alreadyListed: [] },
        { codes: ["M 1", "M 4"], newCourses: ["M 4"], newUnits: range(4), alreadyListed: ["M 1"] },
      ]);
    }
  });

  it("says which courses were chosen together", () => {
    const plan = madeUpPlan([{ id: "pair", options: [["M 2", "M 3"], ["M 4"]] }]);
    const list = buildCourseList(plan, pick(plan, { 1: 0 }));
    expect(course(list, "M 2").reasons).toEqual([{ kind: "chosen", choiceId: "pair", takenWith: ["M 3"] }]);
  });

  it("counts a course picked for two choices once, and credits the first", () => {
    const plan = madeUpPlan([
      { id: "one", options: [["M 1"], ["M 2"]] },
      { id: "two", tag: "B", options: [["M 1"], ["M 3"]] },
    ]);
    const list = buildCourseList(plan, pick(plan, { 1: 0, 2: 0 }));
    expect(list.courseCount).toBe(1);
    expect(list.units).toEqual(range(4));
    expect(course(list, "M 1")).toMatchObject({
      schools: [{ tag: "A" }, { tag: "B" }],
      reasons: [{ kind: "chosen", choiceId: "one" }, { kind: "covers", choiceId: "two" }],
    });
  });

  it("reopens a covered choice when the pick that covered it changes", () => {
    const plan = madeUpPlan([
      { id: "one", options: [["M 1"], ["M 2"]] },
      { id: "two", tag: "B", options: [["M 1"], ["M 3"]] },
    ]);
    const covered = pick(plan, { 1: 0 });
    expect(choice(buildCourseList(plan, covered), 2).state).toBe("covered");
    expect(choice(buildCourseList(plan, pick(plan, { 1: 1 }, covered)), 2).state).toBe("open");
  });

  it("does not warn when another option completes the choice without sharing", () => {
    const plan = madeUpPlan([
      { id: "base", options: [["M 1"]] },
      { id: "other", tag: "B", options: [["M 2"]] },
      { id: "either", options: [["M 1"], ["M 2"]] },
    ]);
    expect(buildCourseList(plan, {}).sharedUses).toEqual([]);
  });
});

describe("totals", () => {
  it("keeps unit ranges as ranges", () => {
    const plan = madeUpPlan([{ id: "a", options: [["M 1", "M 2"]] }], { "M 1": { units: "3-4" }, "M 2": { units: "1.5" } });
    expect(buildCourseList(plan, {}).units).toEqual({ low: 4.5, high: 5.5 });
  });

  it("handles a plan with no cards", () => {
    expect(buildCourseList(madeUpPlan([]), {})).toMatchObject({ groups: [], courseCount: 0, choicesLeft: 0 });
  });
});
