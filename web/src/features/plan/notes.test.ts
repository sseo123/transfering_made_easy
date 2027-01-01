import { expect, it } from "vitest";
import { buildCourseList, changeRows } from "./course-list";
import { optionNotes } from "./notes";
import { selectOption } from "./selections";
import { cardNumbered, madeUpPlan, realPlan } from "./test-plans";

const plan = realPlan("ucb-ucd");

function notesFor(number: number, code: string) {
  const card = cardNumbered(plan, number);
  return optionNotes(plan, card, card.options.find((option) => option.includes(code))!);
}

it("shows a note only on the option it is about", () => {
  expect(notesFor(9, "CHEM 120")).toEqual([
    { tag: "UCD", codes: ["CHEM 120"], text: "Articulation for Computer Science & Engineering majors only" },
  ]);
  expect(notesFor(9, "PHYS 231")).toEqual([]);
  expect(notesFor(7, "ENGL C1000")).toEqual([]);
});

it("lists each note about the current list once", () => {
  const sequence = "Complete entire sequence at same institution prior to transfer";
  expect(buildCourseList(plan, {}).notes).toEqual([
    { tag: "UCD", codes: ["MATH 193", "MATH 292"], text: sequence },
    { tag: "UCD", codes: ["PHYS 230", "PHYS 231"], text: sequence },
  ]);
});

it("leaves out notes that only repeat the level or rename a university course", () => {
  const texts = buildCourseList(realPlan("ucb-ucla-ucsd-ucd"), {}).notes.map((note) => note.text);
  expect(texts.filter((text) => /required for admission|same course as/i.test(text))).toEqual([]);
});

it("reads a note about any one of several courses", () => {
  const made = madeUpPlan([{ id: "a", options: [["M 1"], ["M 2"]] }]);
  made.cards[0].members[0].sections = [
    {
      letter: "A", header: "", instruction: "", notes: [],
      rows: [{ receiving: "X 1", receiving_courses: [], sending: "", options: [["M 1"], ["M 2"]], notes: ["M 1 OR M 2: Lab required"] }],
    },
  ];
  expect(optionNotes(made, made.cards[0], ["M 2"])).toEqual([{ tag: "A", codes: ["M 2"], text: "Lab required" }]);
});

it("offers Change in one place: the first course a choice added, else the one that covers it", () => {
  const made = madeUpPlan([
    { id: "base", options: [["M 1"]] },
    { id: "covered", options: [["M 1"], ["M 9"]] },
    { id: "pair", options: [["M 1", "M 3", "M 4"], ["M 9", "M 8"]] },
  ]);
  const rows = changeRows(buildCourseList(made, selectOption({}, made.cards[2], 0)));
  expect(Object.fromEntries(rows)).toEqual({ covered: "M 1", pair: "M 3" });
});
