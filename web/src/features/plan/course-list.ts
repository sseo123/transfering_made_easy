/**
 * Turns the planner's cards into one list of courses.
 *
 * A card is one requirement, so the same course can sit on several cards. Here
 * every course is one row, and totals count rows, never cards.
 */
import type { Card, PlanData } from "@/lib/plan-model";
import { choiceTitle } from "./choice-title";
import { optionNotes, type AgreementNote } from "./notes";
import { coreCourses } from "./options";
import { selectedOption, type Selections } from "./selections";
import { compareSubjects, subjectOf } from "./subjects";
import { sumUnits, type Units } from "./units";

export type Level = "required" | "recommended";

export type SchoolUse = { tag: string; level: Level };

/** Why a course is on the list. A new kind of reason (such as a prerequisite) is one more entry here. */
export type Reason =
  | { kind: "required" }
  | { kind: "recommended" }
  /** Added by the student's choice. `takenWith` holds the other courses that choice added. */
  | { kind: "chosen"; choiceId: string; takenWith: string[] }
  /** Already on the list, and also completes this choice. */
  | { kind: "covers"; choiceId: string };

export type CourseRow = {
  type: "course";
  code: string;
  title: string;
  units: string;
  schools: SchoolUse[];
  reasons: Reason[];
};

export type ChoiceOption = {
  codes: string[];
  /** Courses this option would add, and the units they add. */
  newCourses: string[];
  newUnits: Units;
  /** Courses in this option that are on the list anyway. */
  alreadyListed: string[];
};

export type Choice = {
  type: "choice";
  id: string;
  card: Card;
  title: string;
  level: Level;
  /** "covered" means other courses on the list already complete it. */
  state: "open" | "chosen" | "covered";
  options: ChoiceOption[];
  /** Position in `options`, when chosen. */
  selected: number | null;
  /** A saved choice no longer fits, for example after adding a university. */
  outdated: boolean;
  schools: SchoolUse[];
};

export type ListRow = CourseRow | Choice;

export type SubjectGroup = { subject: string; rows: ListRow[]; courseCount: number; units: Units };

/** One course completing several requirements at one university, which that university may not allow. */
export type SharedUse = { tag: string; code: string; requirements: string[] };

export type CourseList = {
  groups: SubjectGroup[];
  /** Recommended by a university but required by none. Never part of the totals. */
  recommended: { rows: ListRow[]; courseCount: number; units: Units };
  /** Every choice, including the ones already settled. */
  choices: Choice[];
  sharedUses: SharedUse[];
  /** ASSIST's small print about courses on the list. */
  notes: AgreementNote[];
  courseCount: number;
  units: Units;
  /** Open required choices. Zero does not mean done: plan.review and plan.unavailable still need showing. */
  choicesLeft: number;
};

type Resolved = {
  card: Card;
  core: string[];
  state: "fixed" | Choice["state"];
  selected: number | null;
  outdated: boolean;
  /** The options now completed: one for a fixed card or a choice made, several when covered more than once. */
  completed: string[][];
  /** Every course this card counts, whether or not it put them on the list. */
  uses: string[];
};

const within = (codes: string[], set: Set<string>) => codes.every((code) => set.has(code));

function contribution(card: Card, core: string[], selected: number | null) {
  return selected === null ? core : card.options[selected];
}

/** Everything taken because of cards at `level`, leaving out one card if asked. */
function takenFrom(cards: Resolved[], level: Level, except?: Resolved) {
  return new Set(
    cards
      .filter((item) => item.card.level === level)
      .flatMap((item) => contribution(item.card, item.core, item === except ? null : item.selected)),
  );
}

/**
 * What a card may treat as already taken. A recommended course is optional, so
 * it can never be what completes a required choice.
 */
function poolFor(cards: Resolved[], card: Resolved) {
  const required = takenFrom(cards, "required", card);
  return card.card.level === "required"
    ? required
    : new Set([...required, ...takenFrom(cards, "recommended", card)]);
}

function resolveCards(plan: PlanData, selections: Selections): Resolved[] {
  const cards: Resolved[] = plan.cards.map((card) => {
    if (card.kind !== "choice") {
      const [courses] = card.options;
      return { card, core: courses, state: "fixed", selected: null, outdated: false, completed: [courses], uses: courses };
    }
    const { index, outdated } = selectedOption(card, selections);
    const core = coreCourses(card);
    return {
      card,
      core,
      state: index === null ? "open" : "chosen",
      selected: index,
      outdated,
      completed: index === null ? [] : [card.options[index]],
      uses: contribution(card, core, index),
    };
  });
  for (const item of cards.filter((candidate) => candidate.state === "open")) {
    const pool = poolFor(cards, item);
    const covering = item.card.options.filter((option) => within(option, pool));
    if (covering.length) {
      item.state = "covered";
      item.outdated = false;
      item.completed = covering;
      item.uses = [...new Set(covering.flat())];
    }
  }
  return cards;
}

function memberLevels(card: Card): SchoolUse[] {
  return card.tags.map((tag) => ({
    tag,
    level: card.members.some((member) => member.tag === tag && member.level === "required")
      ? "required"
      : "recommended",
  }));
}

function schoolsFor(plan: PlanData, cards: Resolved[], code: string): SchoolUse[] {
  const levels = new Map<string, Level>();
  for (const item of cards) {
    if (!item.uses.includes(code)) continue;
    for (const { tag, level } of memberLevels(item.card)) {
      if (level === "required" || !levels.has(tag)) levels.set(tag, level);
    }
  }
  return plan.targets.flatMap(({ tag }) => {
    const level = levels.get(tag);
    return level ? [{ tag, level }] : [];
  });
}

const choiceId = (card: Card) => card.members[0].id;

function toChoice(plan: PlanData, cards: Resolved[], item: Resolved): Choice {
  const pool = poolFor(cards, item);
  return {
    type: "choice",
    id: choiceId(item.card),
    card: item.card,
    title: choiceTitle(item.card),
    level: item.card.level as Level,
    state: item.state as Choice["state"],
    options: item.card.options.map((codes) => {
      const newCourses = codes.filter((code) => !pool.has(code));
      return {
        codes,
        newCourses,
        newUnits: sumUnits(plan, newCourses),
        alreadyListed: codes.filter((code) => pool.has(code)),
      };
    }),
    selected: item.selected,
    outdated: item.outdated,
    schools: memberLevels(item.card),
  };
}

function reasonsFor(code: string, certain: Record<Level, Set<string>>, cards: Resolved[], choices: Choice[]): Reason[] {
  const reasons: Reason[] = [];
  if (certain.required.has(code)) reasons.push({ kind: "required" });
  else if (certain.recommended.has(code)) reasons.push({ kind: "recommended" });

  // When two choices pick the same course, the first one added it.
  let added = false;
  for (const choice of choices) {
    if (choice.state === "open") continue;
    const item = cards.find((candidate) => candidate.card === choice.card)!;
    if (!item.uses.includes(code) || item.core.includes(code)) continue;
    const isCertain = (other: string) =>
      certain.required.has(other) || (choice.level === "recommended" && certain.recommended.has(other));
    if (choice.state === "chosen" && !added && !isCertain(code)) {
      added = true;
      const takenWith = item.uses.filter((other) => other !== code && !item.core.includes(other) && !isCertain(other));
      reasons.push({ kind: "chosen", choiceId: choice.id, takenWith });
    } else {
      reasons.push({ kind: "covers", choiceId: choice.id });
    }
  }
  return reasons;
}

/** The subject most of the options share. A tie goes to the first option. */
function subjectOfChoice(plan: PlanData, choice: Choice): string {
  const core = coreCourses(choice.card);
  const counts = new Map<string, number>();
  for (const option of choice.card.options) {
    const own = option.filter((code) => !core.includes(code));
    for (const subject of new Set(own.map((code) => subjectOf(plan.courses[code])))) {
      counts.set(subject, (counts.get(subject) ?? 0) + 1);
    }
  }
  const [top] = [...counts].sort((a, b) => b[1] - a[1]);
  return top[0];
}

/**
 * Certain courses first, by code. Then choices in the planner's order, where a
 * settled choice's courses stand in the place its open row had.
 */
function orderRows(courses: CourseRow[], certain: Set<string>, choices: Choice[]): ListRow[] {
  const byCode = (a: CourseRow, b: CourseRow) => a.code.localeCompare(b.code, "en", { numeric: true });
  const rows: ListRow[] = courses.filter((row) => certain.has(row.code)).sort(byCode);
  let rest = courses.filter((row) => !certain.has(row.code)).sort(byCode);
  for (const choice of choices) {
    if (choice.state === "open") {
      rows.push(choice);
      continue;
    }
    const belongs = (row: CourseRow) =>
      row.reasons.some((reason) => reason.kind === "chosen" && reason.choiceId === choice.id);
    rows.push(...rest.filter(belongs));
    rest = rest.filter((row) => !belongs(row));
  }
  return [...rows, ...rest];
}

/**
 * Only what a choice adds is flagged. When ASSIST itself names one course for
 * two requirements ("MATH 194" and "MATH 194 AND MATH 294"), that is its answer.
 */
function findSharedUses(cards: Resolved[], choices: Choice[]): SharedUse[] {
  const titles = new Map(choices.map((choice) => [choice.card, choice.title]));
  const requirementsUsing = (tag: string, code: string) =>
    cards
      .filter((item) => item.uses.includes(code))
      .flatMap(({ card }) =>
        card.members.filter((member) => member.tag === tag).map((member) => titles.get(card) ?? member.label),
      );

  const found = new Map<string, SharedUse>();
  for (const item of cards) {
    if (item.state === "fixed") continue;
    for (const tag of item.card.tags) {
      const shared = item.completed.map((option) =>
        option
          .filter((code) => !item.core.includes(code))
          .map((code) => ({ tag, code, requirements: requirementsUsing(tag, code) }))
          .filter(({ requirements }) => requirements.length > 1),
      );
      // One option that shares nothing is enough to complete the choice cleanly.
      if (shared.some((uses) => uses.length === 0)) continue;
      for (const use of shared[0] ?? []) found.set(`${use.tag}|${use.code}`, use);
    }
  }
  return [...found.values()];
}

function listNotes(plan: PlanData, cards: Resolved[]): AgreementNote[] {
  const notes = cards.flatMap((item) => item.completed.flatMap((option) => optionNotes(plan, item.card, option)));
  return [...new Map(notes.map((note) => [JSON.stringify(note), note])).values()];
}

/** Every row in the order the page shows them. */
export function pageRows(list: CourseList): ListRow[] {
  return [...list.groups.flatMap((group) => group.rows), ...list.recommended.rows];
}

/**
 * The one course row where each settled choice can be changed: the first course
 * it added, or else the first course that covers it.
 */
export function changeRows(list: CourseList): Map<string, string> {
  const found = new Map<string, string>();
  for (const kind of ["chosen", "covers"] as const) {
    for (const row of pageRows(list)) {
      if (row.type !== "course") continue;
      for (const reason of row.reasons) {
        if (reason.kind === kind && !found.has(reason.choiceId)) found.set(reason.choiceId, row.code);
      }
    }
  }
  return found;
}

export function buildCourseList(plan: PlanData, selections: Selections): CourseList {
  const cards = resolveCards(plan, selections);
  const choices = cards.filter((item) => item.state !== "fixed").map((item) => toChoice(plan, cards, item));

  const taken = { required: takenFrom(cards, "required"), recommended: takenFrom(cards, "recommended") };
  const coreAt = (level: Level) =>
    new Set(cards.filter((item) => item.card.level === level).flatMap((item) => item.core));
  const certain = { required: coreAt("required"), recommended: coreAt("recommended") };

  const toRow = (code: string): CourseRow => ({
    type: "course",
    code,
    title: plan.courses[code]?.title ?? "",
    units: plan.courses[code]?.units ?? "",
    schools: schoolsFor(plan, cards, code),
    reasons: reasonsFor(code, certain, cards, choices),
  });

  const requiredChoices = choices.filter((choice) => choice.level === "required");
  const requiredCodes = [...taken.required];
  const openSubjects = requiredChoices
    .filter((choice) => choice.state === "open")
    .map((choice) => subjectOfChoice(plan, choice));
  const subjects = new Set([...requiredCodes.map((code) => subjectOf(plan.courses[code])), ...openSubjects]);

  const groups = [...subjects].sort(compareSubjects).map((subject) => {
    const codes = requiredCodes.filter((code) => subjectOf(plan.courses[code]) === subject);
    return {
      subject,
      rows: orderRows(
        codes.map(toRow),
        certain.required,
        requiredChoices.filter((choice) => choice.state !== "open" || subjectOfChoice(plan, choice) === subject),
      ),
      courseCount: codes.length,
      units: sumUnits(plan, codes),
    };
  });

  const optionalCodes = [...taken.recommended].filter((code) => !taken.required.has(code));

  return {
    groups,
    recommended: {
      rows: orderRows(
        optionalCodes.map(toRow),
        certain.recommended,
        choices.filter((choice) => choice.level === "recommended"),
      ),
      courseCount: optionalCodes.length,
      units: sumUnits(plan, optionalCodes),
    },
    choices,
    sharedUses: findSharedUses(cards, choices),
    notes: listNotes(plan, cards),
    courseCount: requiredCodes.length,
    units: sumUnits(plan, requiredCodes),
    choicesLeft: requiredChoices.filter((choice) => choice.state === "open").length,
  };
}
