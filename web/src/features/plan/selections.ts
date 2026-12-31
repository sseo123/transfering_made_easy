import type { Card } from "@/lib/plan-model";
import { courseSetKey } from "./options";

/**
 * A student's choices: requirement id -> the courses picked for it.
 *
 * Saved by requirement and course because card numbers and option positions
 * both shift when a university is added or an agreement is refreshed.
 */
export type Selections = Record<string, string[]>;

export type Selected = {
  /** Position in card.options, or null when nothing usable is saved. */
  index: number | null;
  /** Something was saved but no longer fits, so the student has to look again. */
  outdated: boolean;
};

export function selectedOption(card: Card, selections: Selections): Selected {
  const saved = new Set(
    card.members.flatMap((member) => (selections[member.id] ? [courseSetKey(selections[member.id])] : [])),
  );
  if (saved.size === 0) return { index: null, outdated: false };
  // Requirements that were answered differently can end up sharing a card when
  // a university is added. Neither answer is safe to assume.
  const [only] = saved;
  const index = saved.size === 1 ? card.options.findIndex((option) => courseSetKey(option) === only) : -1;
  return index === -1 ? { index: null, outdated: true } : { index, outdated: false };
}

export function selectOption(selections: Selections, card: Card, index: number): Selections {
  const codes = card.options[index];
  if (!codes) return selections;
  return { ...selections, ...Object.fromEntries(card.members.map((member) => [member.id, codes])) };
}

export function clearSelection(selections: Selections, card: Card): Selections {
  const ids = new Set(card.members.map((member) => member.id));
  return Object.fromEntries(Object.entries(selections).filter(([id]) => !ids.has(id)));
}

/** Storage can hold anything, including an older format. */
export function readSelections(value: unknown): Selections {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  const entries = Object.entries(value as Record<string, unknown>).filter(
    (entry): entry is [string, string[]] =>
      Array.isArray(entry[1]) && entry[1].every((code) => typeof code === "string"),
  );
  return Object.fromEntries(entries);
}

export const SELECTIONS_KEY = "transferly.selections";
export const LAST_PLAN_KEY = "transferly.lastPlan";
