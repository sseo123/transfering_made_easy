import { Card, Choices, PlanData, choiceCards, optionKey } from "@/lib/plan-model";

/** A saved pick is tied to the requirement's schools and the chosen courses, not list position. */
export type SavedChoice = {
  members: { tag: string; label: string }[];
  option: string[];
};

export type SavedSelections = {
  choices: SavedChoice[];
};

function memberKey(member: { tag: string; label: string }) {
  return `${member.tag}|${member.label}`;
}

function optionId(option: string[]) {
  return optionKey([...option].sort());
}

function overlapCount(card: Card, members: { tag: string; label: string }[]) {
  const wanted = new Set(members.map(memberKey));
  return card.members.filter((member) => wanted.has(memberKey(member))).length;
}

export function savedChoiceFrom(card: Card, optionIndex: number): SavedChoice | null {
  const option = card.options[optionIndex];
  if (!option) return null;
  return {
    members: card.members.map((member) => ({ tag: member.tag, label: member.label })),
    option: [...option],
  };
}

export function choicesFromCards(plan: PlanData, choices: Choices): SavedChoice[] {
  const saved: SavedChoice[] = [];
  for (const card of choiceCards(plan)) {
    const index = choices[String(card.number)];
    if (index === undefined) continue;
    const item = savedChoiceFrom(card, index);
    if (item) saved.push(item);
  }
  return saved;
}

function findOptionIndex(card: Card, option: string[]) {
  const wanted = optionId(option);
  return card.options.findIndex((candidate) => optionId(candidate) === wanted);
}

/**
 * Reapply saved picks onto a newly built plan. Adding a school can move cards,
 * so a pick is kept only when the same requirement still offers the same courses.
 */
export function applySavedChoices(plan: PlanData, saved: SavedChoice[]): { choices: Choices; dropped: string[] } {
  const choices: Choices = {};
  const dropped: string[] = [];
  const used = new Set<number>();

  for (const item of saved) {
    const ranked = choiceCards(plan)
      .filter((card) => !used.has(card.number))
      .map((card) => ({
        card,
        overlap: overlapCount(card, item.members),
        optionIndex: findOptionIndex(card, item.option),
      }))
      .filter((row) => row.overlap > 0 && row.optionIndex >= 0)
      .sort((a, b) => b.overlap - a.overlap);

    const match = ranked[0];
    if (!match) {
      const title = item.members[0]?.label || item.option.join(" and ");
      dropped.push(title);
      continue;
    }
    used.add(match.card.number);
    choices[String(match.card.number)] = match.optionIndex;
  }

  return { choices, dropped };
}

export const SELECTIONS_KEY = "transferly.selections";
export const LAST_PLAN_KEY = "transferly.lastPlan";
