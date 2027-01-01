import type { Course } from "@/lib/plan-model";

/**
 * ASSIST's subject names differ between colleges, so they are matched by word.
 * The first match wins: "Art History" is a humanity, "Language Arts" is English.
 */
const GROUPS: { name: string; matches: RegExp }[] = [
  { name: "Mathematics", matches: /\b(math|statistic)/i },
  { name: "Computer Science", matches: /\b(comput|programming|information (systems|technology))/i },
  { name: "Physics & Engineering", matches: /\b(physics|engineering|electronics)/i },
  { name: "English & Communication", matches: /\b(english|language arts|communicat|speech|journalism|literature)/i },
  { name: "Arts & Humanities", matches: /\b(arts?\b|music|dance|drama|theat|film|philosoph|humanit|religio)/i },
  {
    name: "Social Science & Economics",
    matches: /\b(econom|politic|government|psycholog|sociolog|anthropolog|history|geograph|social)/i,
  },
  {
    name: "Science",
    matches:
      /\b(bio|chemi|geolog|astronom|anatom|physiolog|microbio|botan|zoolog|ecolog|oceanograph|environmental|earth|physical science)/i,
  },
];

const PAGE_ORDER = [
  "Mathematics",
  "Physics & Engineering",
  "Science",
  "Computer Science",
  "English & Communication",
  "Social Science & Economics",
  "Arts & Humanities",
];

const UNKNOWN = "Other";

/** A subject no group claims keeps ASSIST's own name, so it still reads sensibly at any college. */
export function subjectOf(course: Course | undefined): string {
  const subject = course?.subject;
  if (!subject) return UNKNOWN;
  return GROUPS.find((group) => group.matches.test(subject))?.name ?? subject;
}

export function compareSubjects(a: string, b: string): number {
  const place = (name: string) => {
    if (name === UNKNOWN) return PAGE_ORDER.length + 1;
    const index = PAGE_ORDER.indexOf(name);
    return index === -1 ? PAGE_ORDER.length : index;
  };
  return place(a) - place(b) || a.localeCompare(b);
}
