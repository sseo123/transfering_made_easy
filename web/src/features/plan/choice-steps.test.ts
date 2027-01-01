import { expect, it } from "vitest";
import { describeChange, followingChoice, openChoices } from "./choice-steps";
import { buildCourseList } from "./course-list";
import { clearSelection, selectOption, type Selections } from "./selections";
import { madeUpPlan } from "./test-plans";

const plan = madeUpPlan([
  { id: "one", options: [["M 1"], ["M 2"]] },
  { id: "two", tag: "B", options: [["M 1"], ["M 3"]] },
  { id: "three", options: [["M 4", "M 5"], ["M 6"]] },
  { id: "extra", level: "recommended", options: [["M 7"], ["M 8"]] },
]);
const [one, two, three, extra] = plan.cards;

function step(from: Selections, card: typeof one, index: number | null) {
  const before = buildCourseList(plan, from);
  const next = index === null ? clearSelection(from, card) : selectOption(from, card, index);
  const after = buildCourseList(plan, next);
  const acted = before.choices.find((choice) => choice.card === card)!;
  return {
    next,
    message: describeChange(before, after, acted, index === null ? null : acted.options[index]),
    following: followingChoice(before, after, acted),
  };
}

it("lists only required choices as left to make", () => {
  expect(openChoices(buildCourseList(plan, {}))).toEqual(["one", "two", "three"]);
});

it("opens the next choice below, skipping one the pick just covered", () => {
  expect(step({}, one, 1).following).toBe("two");
  const covering = step({}, one, 0);
  expect(covering.following).toBe("three");
  expect(covering.message).toBe("M 1 added. This also covers One course from a list.");
});

it("does not go back up the page, or advance from a change or a recommended pick", () => {
  expect(step({}, three, 0).following).toBeNull();
  expect(step(selectOption({}, one, 0), one, 1).following).toBeNull();
  expect(step({}, extra, 0).following).toBeNull();
});

it("names every new course in a set, and says when nothing was added", () => {
  expect(step({}, three, 0).message).toBe("M 4 and M 5 added.");
  const onlyList = selectOption(selectOption({}, one, 0), three, 1);
  expect(step(onlyList, two, 0).message).toBe("M 1 already covers One course from a list.");
});

it("says what a change opened again", () => {
  expect(step(selectOption({}, one, 0), one, 1).message).toBe("M 2 added. One course from a list is open again.");
  expect(step(selectOption({}, three, 0), three, null).message).toBe("One option from a list is open again.");
});

it("does not claim a cleared choice is open when another course covers it", () => {
  const both = selectOption(selectOption({}, one, 0), two, 1);
  expect(step(both, two, null).message).toBe(
    "Your pick for One course from a list is cleared. Other courses already cover it.",
  );
});
