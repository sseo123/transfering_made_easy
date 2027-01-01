import { pageRows, type Choice, type CourseList } from "./course-list";

const joinNames = (names: string[]) =>
  names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;

const areOrIs = (names: string[]) => (names.length > 1 ? "are" : "is");

/** Required choices still to make, in page order. */
export function openChoices(list: CourseList): string[] {
  return pageRows(list).flatMap((row) => (row.type === "choice" && row.level === "required" ? [row.id] : []));
}

/**
 * The choice to open after picking for `acted`. It looks only further down the
 * page, so nothing above the student moves. Changing an earlier pick opens nothing.
 */
export function followingChoice(before: CourseList, after: CourseList, acted: Choice): string | null {
  if (acted.state !== "open" || acted.level !== "required") return null;
  const queue = openChoices(before);
  const stillOpen = new Set(openChoices(after));
  return queue.slice(queue.indexOf(acted.id) + 1).find((id) => stillOpen.has(id)) ?? null;
}

/** What just changed in words, including choices it settled or opened elsewhere. `picked` is null after clearing. */
export function describeChange(
  before: CourseList,
  after: CourseList,
  acted: Choice,
  picked: Choice["options"][number] | null,
): string {
  const was = new Map(before.choices.map((choice) => [choice.id, choice.state]));
  const nowIn = (state: Choice["state"]) =>
    after.choices.filter((choice) => choice.id !== acted.id && choice.state === state);
  const covered = nowIn("covered").filter(({ id }) => was.get(id) === "open").map(({ title }) => title);
  const reopened = nowIn("open").filter(({ id }) => was.get(id) !== "open").map(({ title }) => title);

  const parts: string[] = [];
  if (picked) {
    const codes = picked.newCourses.length ? picked.newCourses : picked.codes;
    parts.push(picked.newCourses.length ? `${joinNames(codes)} added.` : `${joinNames(codes)} already covers ${acted.title}.`);
  } else if (after.choices.find(({ id }) => id === acted.id)?.state === "covered") {
    parts.push(`Your pick for ${acted.title} is cleared. Other courses already cover it.`);
  } else {
    reopened.unshift(acted.title);
  }
  if (covered.length) parts.push(`This also covers ${joinNames(covered)}.`);
  if (reopened.length) parts.push(`${joinNames(reopened)} ${areOrIs(reopened)} open again.`);
  return parts.join(" ");
}
