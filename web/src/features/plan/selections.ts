import type { Card, Choices, PlanData } from "@/lib/plan-model";
import { choiceCards } from "@/lib/plan-model";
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

export function readSelections(value: unknown): Selections {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  const entries = Object.entries(value as Record<string, unknown>).filter(
    (entry): entry is [string, string[]] =>
      Array.isArray(entry[1]) && entry[1].every((code) => typeof code === "string"),
  );
  return Object.fromEntries(entries);
}

/**
 * Map saved requirement picks onto the current cards. Card numbers can move
 * when a school is added; requirement ids stay put. A pick that no longer
 * fits is left open and named in `dropped`.
 */
export function applyPlanSelections(
  plan: PlanData,
  selections: Selections,
): { choices: Choices; dropped: string[]; selections: Selections } {
  const choices: Choices = {};
  const dropped: string[] = [];
  let next = selections;

  for (const card of choiceCards(plan)) {
    const selected = selectedOption(card, next);
    if (selected.index !== null) {
      choices[String(card.number)] = selected.index;
      continue;
    }
    if (!selected.outdated) continue;
    dropped.push(card.members[0]?.label || card.options[0]?.join(" and ") || "a previous choice");
    next = clearSelection(next, card);
  }

  return { choices, dropped, selections: next };
}

export const SELECTIONS_KEY = "transferly.selections";
export const LAST_PLAN_KEY = "transferly.lastPlan";
