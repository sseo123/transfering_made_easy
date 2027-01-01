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
  /** ASSIST's own words for the level. It often repeats them as a note. */
  level_reason: string;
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

export function unitBounds(units: string): [number, number] {
  const parts = units
    .split("-")
    .map((part) => Number(part))
    .filter((part) => Number.isFinite(part));
  if (!parts.length) return [0, 0];
  return [Math.min(...parts), Math.max(...parts)];
}

export function shortSchool(name: string) {
  return name
    .replace("University of California, ", "UC ")
    .replace("California State University, ", "")
    .replace("California Polytechnic University, ", "Cal Poly ");
}
