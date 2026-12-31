import type { Card } from "@/lib/plan-model";

/** Two options are the same when they hold the same courses, in any order. */
export const courseSetKey = (codes: string[]) => [...codes].sort().join("|");

/** The courses found in every option: the student takes these whatever they choose. */
export function coreCourses(card: Card): string[] {
  const [first = [], ...rest] = card.options;
  return first.filter((code) => rest.every((option) => option.includes(code)));
}
