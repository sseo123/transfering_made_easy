"use client";

import type { PlanData } from "@/lib/plan-model";
import { noteId } from "./AssistNotes";
import { ChoicePanel } from "./ChoicePanel";
import type { Choice, CourseRow, Level, ListRow, Reason } from "./course-list";
import { SchoolBadges } from "./SchoolBadges";
import { sumUnits, unitsText } from "./units";
import type { ChoiceFlow } from "./useChoiceFlow";

/** What every row needs to know about the page it is on. */
export type ListContext = {
  plan: PlanData;
  flow: ChoiceFlow;
  names: Record<string, string>;
  choices: Map<string, Choice>;
  changeRows: Map<string, string>;
};

type ChoiceReason = Extract<Reason, { choiceId: string }>;

const panelId = (choice: Choice) => `options-${choice.id}`;

function Panel({ choice, context: { plan, names, flow } }: { choice: Choice; context: ListContext }) {
  if (flow.openId !== choice.id) return null;
  return (
    <ChoicePanel
      id={panelId(choice)}
      plan={plan}
      choice={choice}
      names={names}
      onPick={(index) => flow.pick(choice, index)}
      onClear={() => flow.clear(choice)}
      onClose={() => flow.close(choice.id)}
    />
  );
}

function RowShell({ choice, context, children }: { choice?: Choice; context: ListContext; children: React.ReactNode }) {
  return (
    <li
      className="scroll-mb-4 scroll-mt-32 print:break-inside-avoid"
      onKeyDown={(event) => {
        if (event.key === "Escape" && choice) context.flow.close(choice.id);
      }}
    >
      {children}
      {choice && <Panel choice={choice} context={context} />}
    </li>
  );
}

function reasonText(reason: ChoiceReason, choice: Choice, isChangeRow: boolean) {
  const title = choice.title + (choice.level === "recommended" ? " (recommended)" : "");
  if (reason.kind === "covers") return `Also covers ${title}`;
  if (isChangeRow || !reason.takenWith.length) return `Your choice for ${title}`;
  return `Taken with ${reason.takenWith.join(" and ")} for ${title}`;
}

function CourseItem({ row, level, context }: { row: CourseRow; level: Level; context: ListContext }) {
  const { plan, flow, names, choices, changeRows } = context;
  const reasons = row.reasons.filter((reason): reason is ChoiceReason => "choiceId" in reason);
  const open = reasons.find(
    ({ choiceId }) => choiceId === flow.openId && changeRows.get(choiceId) === row.code,
  );
  const shared = flow.list.sharedUses.filter((use) => use.code === row.code);
  const notes = flow.list.notes.flatMap((note, index) => (note.codes.includes(row.code) ? [index] : []));

  return (
    <RowShell choice={open && choices.get(open.choiceId)} context={context}>
      <div className="px-4 py-3 sm:px-5">
        <div className="flex flex-col gap-x-4 gap-y-1.5 sm:flex-row sm:items-baseline sm:justify-between">
          <p>
            <span className="font-semibold">{row.code}</span>{" "}
            <span className="text-neutral-600">
              {row.title}
              {row.units && (
                <span className="whitespace-nowrap"> · {unitsText(sumUnits(plan, [row.code]))}</span>
              )}
            </span>
            {notes.map((index) => (
              <a
                key={index}
                href={`#${noteId(index)}`}
                aria-label={`Note ${index + 1}`}
                className="ml-1.5 px-0.5 align-super text-[11px] text-neutral-600 underline"
              >
                {index + 1}
              </a>
            ))}
          </p>
          <SchoolBadges schools={row.schools} names={names} level={level} />
        </div>
        {reasons.map((reason) => {
          const choice = choices.get(reason.choiceId)!;
          const isChangeRow = changeRows.get(choice.id) === row.code;
          return (
            <p key={choice.id} className="mt-1 text-sm text-neutral-600">
              {reasonText(reason, choice, isChangeRow)}
              {isChangeRow && (
                <span className="print:hidden">
                  {" · "}
                  <button
                    type="button"
                    data-choice={choice.id}
                    aria-label={`Change ${choice.title}`}
                    aria-expanded={flow.openId === choice.id}
                    aria-controls={panelId(choice)}
                    onClick={() => flow.toggle(choice.id)}
                    className="-my-2 py-2 text-black underline underline-offset-2"
                  >
                    Change
                  </button>
                </span>
              )}
            </p>
          );
        })}
        {shared.map((use) => (
          <p key={use.tag} className="mt-1 text-sm text-neutral-600">
            {names[use.tag]} would count this for {use.requirements.join(" and ")}. Confirm with them that one course can
            do both.
          </p>
        ))}
      </div>
    </RowShell>
  );
}

function OpenChoiceItem({ choice, level, context }: { choice: Choice; level: Level; context: ListContext }) {
  const { flow, names } = context;
  const open = flow.openId === choice.id;
  return (
    <RowShell choice={choice} context={context}>
      <button
        type="button"
        data-choice={choice.id}
        aria-expanded={open}
        aria-controls={panelId(choice)}
        onClick={() => flow.toggle(choice.id)}
        className="flex min-h-11 w-full flex-col gap-x-4 gap-y-1.5 px-4 py-3 text-left hover:bg-neutral-50 sm:flex-row sm:items-center sm:justify-between sm:px-5"
      >
        <span className="flex items-start gap-3">
          <span
            className={`shrink-0 border border-black px-2.5 py-1 text-xs print:bg-white print:text-black ${
              choice.level === "required" ? "bg-black text-white" : "bg-white"
            }`}
          >
            Choose
          </span>
          <span className="pt-px">
            <span className="font-semibold">{choice.title}</span>{" "}
            <span className="whitespace-nowrap text-neutral-600">{choice.options.length} options</span>
            {choice.outdated && (
              <span className="block text-sm text-neutral-600">Your earlier pick no longer fits this plan.</span>
            )}
          </span>
        </span>
        <SchoolBadges schools={choice.schools} names={names} level={level} />
      </button>
    </RowShell>
  );
}

export function CourseListRow({ row, level, context }: { row: ListRow; level: Level; context: ListContext }) {
  return row.type === "course" ? (
    <CourseItem row={row} level={level} context={context} />
  ) : (
    <OpenChoiceItem choice={row} level={level} context={context} />
  );
}
