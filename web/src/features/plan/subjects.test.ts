import { expect, it } from "vitest";
import { compareSubjects, subjectOf } from "./subjects";

const group = (subject: string) => subjectOf({ code: "", title: "", units: "", subject });

it.each([
  ["Mathematics", "Mathematics"],
  ["Statistics", "Mathematics"],
  ["Physics", "Physics & Engineering"],
  ["Computer Science", "Computer Science"],
  ["Political Science", "Social Science & Economics"],
  ["Economics", "Social Science & Economics"],
  ["History", "Social Science & Economics"],
  ["Art History", "Arts & Humanities"],
  ["Philosophy", "Arts & Humanities"],
  ["Biological Science", "Science"],
  ["Physiology", "Science"],
  ["Communication Studies", "English & Communication"],
])("%s belongs to %s", (subject, expected) => {
  expect(group(subject)).toBe(expected);
});

it("keeps ASSIST's name for a subject it does not know", () => {
  expect(group("Physical Education")).toBe("Physical Education");
  expect(group("")).toBe("Other");
  expect(subjectOf(undefined)).toBe("Other");
});

it("orders known subjects first and Other last", () => {
  expect(["Other", "Kinesiology", "Science", "Mathematics"].sort(compareSubjects)).toEqual([
    "Mathematics", "Science", "Kinesiology", "Other",
  ]);
});
