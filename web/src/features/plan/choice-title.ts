import type { AgreementRow, Card } from "@/lib/plan-model";
import { coreCourses, courseSetKey } from "./options";

/** Headings that say how a list is used, not what is on it. */
const GENERIC_HEADING =
  /required|recommend|lower division|upper division|major|preparation|admission|transfer|course|prerequisite/i;

const LOWERCASE_WORDS = new Set(["and", "or", "of", "for", "the", "in", "to", "a"]);

function titleCase(text: string) {
  if (text !== text.toUpperCase()) return text;
  return text
    .toLowerCase()
    .split(" ")
    .map((word, index) =>
      index > 0 && LOWERCASE_WORDS.has(word) ? word : word.replace(/[a-z]/, (letter) => letter.toUpperCase()),
    )
    .join(" ");
}

function rowTitle(row: AgreementRow) {
  const titles = row.receiving_courses.map((course) => course.title).filter(Boolean);
  if (titles.length) return `${titles.join(" and ")} (${row.receiving})`;
  return row.receiving.replace(/^Courses that satisfy /i, "");
}

/** What the student is choosing, in words. ASSIST often only says "Complete 1 course from the following". */
export function choiceTitle(card: Card): string {
  const core = coreCourses(card);
  const parts = card.options.map((option) => courseSetKey(option.filter((code) => !core.includes(code))));

  const rows = card.members.flatMap((member) => member.sections.flatMap((section) => section.rows));
  const row = rows.find((candidate) => {
    const accepted = new Set(candidate.options.map(courseSetKey));
    return parts.every((part) => accepted.has(part));
  });
  if (row) return rowTitle(row);

  const heading = card.members.map((member) => member.heading).find((text) => text && !GENERIC_HEADING.test(text));
  if (heading) return titleCase(heading);

  return card.options.every((option) => option.length - core.length === 1)
    ? "One course from a list"
    : "One option from a list";
}
