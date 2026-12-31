export type Course = { code: string; title: string; units: string; subject: string };

export type ReceivingCourse = { code: string; title: string; units: string };

/** One line of an agreement: the university's side, and the college courses that count for it. */
export type AgreementRow = {
  receiving: string;
  receiving_courses: ReceivingCourse[];
  sending: string;
  options: string[][];
  notes: string[];
};

export type Section = { letter: string; header: string; instruction: string; notes: string[]; rows: AgreementRow[] };

export type Member = {
  /** Stays the same between downloads. Save choices against this, never against a card number. */
  id: string;
  tag: string;
  level: string;
  heading: string;
  kind: string;
  label: string;
  instruction: string;
  options: string[][];
  sections: Section[];
  notes: string[];
  review_reason: string;
};

export type Card = {
  number: number;
  level: string;
  kind: "course" | "and" | "choice";
  options: string[][];
  members: Member[];
  tags: string[];
  overlaps: Record<string, number[]>;
  covered: boolean[];
};

export type Target = { tag: string; school: string; major: string; year: string; url: string };

export type PlanData = {
  college: string;
  requested_year?: string;
  targets: Target[];
  cards: Card[];
  unavailable: Member[];
  review: Member[];
  courses: Record<string, Course>;
};

export type Choices = Record<string, number>;

export function optionKey(option: string[]) {
  return option.join(" + ");
}

export function unitsLabel(units: string) {
  if (!units) return "";
  return units.includes("-") ? `${units} units` : `${units} units`;
}

export function unitBounds(units: string): [number, number] {
  const parts = units
    .split("-")
    .map((part) => Number(part))
    .filter((part) => Number.isFinite(part));
  if (!parts.length) return [0, 0];
  return [Math.min(...parts), Math.max(...parts)];
}

export function fixedCards(plan: PlanData) {
  return plan.cards.filter((card) => card.kind !== "choice");
}

export function choiceCards(plan: PlanData) {
  return plan.cards.filter((card) => card.kind === "choice");
}

export function takenCourses(plan: PlanData, choices: Choices) {
  const taken = new Set<string>();
  for (const card of fixedCards(plan)) {
    for (const code of card.options[0] || []) taken.add(code);
  }
  for (const card of choiceCards(plan)) {
    const index = choices[String(card.number)];
    if (index === undefined) continue;
    for (const code of card.options[index] || []) taken.add(code);
  }
  return taken;
}

export function optionCovered(option: string[], taken: Set<string>) {
  return option.length > 0 && option.every((code) => taken.has(code));
}

export function requirementDone(card: Card, choices: Choices, taken: Set<string>) {
  if (choices[String(card.number)] !== undefined) return true;
  return card.options.some((option) => optionCovered(option, taken));
}

export function chosenOption(card: Card, choices: Choices, taken: Set<string>) {
  const index = choices[String(card.number)];
  if (index !== undefined) return card.options[index];
  return card.options.find((option) => optionCovered(option, taken));
}

export function schoolsForCourse(plan: PlanData, choices: Choices, code: string) {
  const taken = takenCourses(plan, choices);
  const tags = new Set<string>();
  for (const card of plan.cards) {
    const option =
      card.kind === "choice" ? chosenOption(card, choices, taken) : card.options[0];
    if (option?.includes(code)) card.tags.forEach((tag) => tags.add(tag));
  }
  return plan.targets.map((target) => target.tag).filter((tag) => tags.has(tag));
}

const GROUPS: { name: string; prefixes: string[] }[] = [
  { name: "Mathematics", prefixes: ["MATH"] },
  { name: "Physics & Engineering", prefixes: ["PHYS", "ENGIN", "ENGR", "ENGRT", "EGR"] },
  { name: "Science", prefixes: ["CHEM", "BIOL", "BIO", "BIOSC", "ANAT", "PHYSO", "GEOL", "ASTR"] },
  { name: "Computer Science", prefixes: ["COMSC", "CIS", "CS", "COMP"] },
  {
    name: "Social Science & Economics",
    prefixes: ["ECON", "POLS", "POLSC", "PSYCH", "PSYC", "SOC", "SOCI", "ANTHR", "HIST", "PHIL"],
  },
];

export function subjectGroup(code: string) {
  const prefix = code.split(" ")[0] || "";
  return GROUPS.find((group) => group.prefixes.includes(prefix))?.name || "Other";
}

export const SUBJECT_ORDER = [...GROUPS.map((group) => group.name), "Other"];

export function shortSchool(name: string) {
  return name
    .replace("University of California, ", "UC ")
    .replace("California State University, ", "")
    .replace("California Polytechnic University, ", "Cal Poly ");
}
