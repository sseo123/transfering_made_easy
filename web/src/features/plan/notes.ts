import type { Card, PlanData } from "@/lib/plan-model";

/** ASSIST's small print, tied to the college courses it is about. */
export type AgreementNote = { tag: string; text: string; codes: string[] };

/** "COM SCI M51A is the same course as EC ENGR M16" only names a university course twice. */
const UNIVERSITY_SIDE = /is the same course as/i;

/**
 * The planner writes a note about particular courses as "PHYS 230 AND PHYS 231: …"
 * or "MATH 192 OR MATH 194: …".
 */
function splitSubject(plan: PlanData, note: string): { codes: string[]; all: boolean; text: string } {
  const at = note.indexOf(": ");
  const codes = at === -1 ? [] : note.slice(0, at).split(/ AND | OR /);
  return codes.length && codes.every((code) => plan.courses[code])
    ? { codes, all: !note.slice(0, at).includes(" OR "), text: note.slice(at + 2) }
    : { codes: [], all: true, text: note };
}

/** The notes that matter to someone taking `option` for this card. */
export function optionNotes(plan: PlanData, card: Card, option: string[]): AgreementNote[] {
  const taken = new Set(option);
  const found = new Map<string, AgreementNote>();
  for (const member of card.members) {
    for (const row of member.sections.flatMap((section) => section.rows)) {
      const accepted = row.options.find((codes) => codes.every((code) => taken.has(code)));
      if (!accepted) continue;
      for (const raw of row.notes) {
        if (raw === member.level_reason || UNIVERSITY_SIDE.test(raw)) continue;
        const { codes, all, text } = splitSubject(plan, raw);
        const about = codes.filter((code) => taken.has(code));
        if (codes.length && (all ? about.length < codes.length : !about.length)) continue;
        const note = { tag: member.tag, text, codes: about.length ? about : accepted };
        found.set(JSON.stringify(note), note);
      }
    }
  }
  return [...found.values()];
}
