import { expect, it } from "vitest";
import { clearSelection, readSelections, selectedOption, selectOption } from "./selections";
import { cardNumbered, madeUpPlan, realPlan } from "./test-plans";

const [card] = madeUpPlan([{ id: "need", options: [["M 1", "M 2"], ["M 3"]] }]).cards;

it("saves a choice for every requirement on the card", () => {
  const shared = cardNumbered(realPlan("ucb-ucd"), 7);
  const saved = selectOption({}, shared, 1);
  expect(Object.keys(saved)).toEqual(shared.members.map((member) => member.id));
  expect(selectedOption(shared, saved)).toEqual({ index: 1, outdated: false });
});

it("finds the option whatever order the courses were saved in", () => {
  expect(selectedOption(card, { need: ["M 2", "M 1"] })).toEqual({ index: 0, outdated: false });
});

it("asks again when the saved courses are no longer an option", () => {
  expect(selectedOption(card, { need: ["M 9"] })).toEqual({ index: null, outdated: true });
});

it("asks again when requirements on one card were answered differently", () => {
  const both = { ...card, members: [card.members[0], { ...card.members[0], id: "second" }] };
  expect(selectedOption(both, { need: ["M 3"], second: ["M 1", "M 2"] })).toEqual({ index: null, outdated: true });
});

it("keeps a choice when a school is added and the card numbers move", () => {
  const before = cardNumbered(realPlan("ucb"), 10);
  const after = realPlan("ucb-ucd").cards.find((other) => other.members.some(({ id }) => id === before.members[0].id))!;
  expect(after.number).not.toBe(before.number);
  const { index } = selectedOption(after, selectOption({}, before, 1));
  expect(after.options[index!]).toEqual(before.options[1]);
});

it("clears only this card and leaves other saved choices alone", () => {
  const other = { "from-another-school": ["M 7"] };
  expect(clearSelection(selectOption(other, card, 0), card)).toEqual(other);
});

it("ignores an option that does not exist", () => {
  expect(selectOption({}, card, 5)).toEqual({});
});

it("ignores stored data that is not a set of choices", () => {
  expect(readSelections(null)).toEqual({});
  expect(readSelections(["M 1"])).toEqual({});
  expect(readSelections({ choices: [{ option: ["M 1"] }], good: ["M 1"], bad: 3 })).toEqual({ good: ["M 1"] });
});

it("brings a choice back when the school that changed it is removed", () => {
  const alone = cardNumbered(realPlan("ucb"), 8);
  const index = alone.options.findIndex(([code]) => code === "ARTHS 191");
  const saved = selectOption({}, alone, index);
  expect(selectedOption(cardNumbered(realPlan("ucb-ucla-ucsd"), 8), saved)).toEqual({ index: null, outdated: true });
  expect(selectedOption(alone, saved)).toEqual({ index, outdated: false });
});
