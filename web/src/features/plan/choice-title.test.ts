import { expect, it } from "vitest";
import { choiceTitle } from "./choice-title";
import { cardNumbered, madeUpPlan, realPlan } from "./test-plans";

it.each([
  ["ucb-ucd", 7, "Reading & Composition A"],
  ["ucb-ucd", 8, "Reading & Composition B"],
  ["ucb-ucd", 9, "Chemistry"],
  ["ucb-ucd", 12, "Discrete Mathematics For Computer Science (ECS 020)"],
  ["ucb-ucd", 13, "Programming & Problem Solving (ECS 036A)"],
  ["ucb-ucd", 19, "The Structure and Interpretation of Computer Programs (COMPSCI 61A)"],
  ["ucb", 9, "One course from a list"],
] as const)("%s card %i is %s", (plan, number, title) => {
  expect(choiceTitle(cardNumbered(realPlan(plan), number))).toBe(title);
});

const titleOf = (heading: string, options: string[][]) => choiceTitle(madeUpPlan([{ id: "a", heading, options }]).cards[0]);

it("skips headings that do not say what the choice is about", () => {
  expect(titleOf("REQUIRED LOWER DIVISION COURSES", [["M 1"], ["M 2"]])).toBe("One course from a list");
  expect(titleOf("SCIENCE OF THE EARTH", [["M 1"], ["M 2"]])).toBe("Science of the Earth");
});

it("does not call a set of courses one course", () => {
  expect(titleOf("", [["M 1", "M 2"], ["M 3"]])).toBe("One option from a list");
});
