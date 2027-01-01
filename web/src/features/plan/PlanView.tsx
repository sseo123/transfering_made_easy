"use client";

import Link from "next/link";
import { Button } from "@/components/ui/Button";
import { RoadmapSection } from "@/features/roadmap/RoadmapSection";
import { APP_NAME } from "@/lib/app";
import { searchHref, type PlanInputs } from "@/lib/plan-address";
import { shortSchool, type PlanData } from "@/lib/plan-model";
import { AssistNotes } from "./AssistNotes";
import { changeRows } from "./course-list";
import { CourseListRow, type ListContext } from "./CourseListRow";
import { ListGroup } from "./ListGroup";
import { NEEDS_REVIEW_ID, NOT_OFFERED_ID, NeedsReview, NotOffered } from "./OtherRequirements";
import { SummaryBar } from "./SummaryBar";
import { unitsText } from "./units";
import { useChoiceFlow } from "./useChoiceFlow";
import { useSelections } from "./useSelections";

/** What picking courses can't settle. Shown with the totals so a finished list never hides it. */
function openGaps(plan: PlanData) {
  const missing = plan.unavailable.filter((member) => member.level === "required").length;
  const unclear = plan.review.length;
  return [
    ...(missing ? [{ text: `${missing} required ${missing === 1 ? "course" : "courses"} not offered here`, href: `#${NOT_OFFERED_ID}` }] : []),
    ...(unclear ? [{ text: `${unclear} ${unclear === 1 ? "rule" : "rules"} to check on ASSIST`, href: `#${NEEDS_REVIEW_ID}` }] : []),
  ];
}

export function PlanView({ plan, inputs }: { plan: PlanData; inputs: PlanInputs }) {
  const { selections, save, clear, kept } = useSelections();
  const flow = useChoiceFlow(plan, selections, save);
  const { list } = flow;
  const names = Object.fromEntries(plan.targets.map((target) => [target.tag, shortSchool(target.school)]));
  const context: ListContext = {
    plan,
    flow,
    names,
    choices: new Map(list.choices.map((choice) => [choice.id, choice])),
    changeRows: changeRows(list),
  };
  const year = plan.requested_year || plan.targets[0]?.year;

  return (
    <div ref={flow.root} className="min-h-screen bg-white text-black">
      <header className="no-print flex items-center justify-between border-b border-neutral-200 px-4 py-3 sm:px-6">
        <Link href="/" className="text-sm font-medium">
          {APP_NAME}
        </Link>
        <Link href={searchHref(inputs)} className="border border-neutral-300 px-3 py-1.5 text-sm">
          Edit search
        </Link>
      </header>

      <main className="mx-auto max-w-4xl px-4 pb-16 pt-6 sm:px-6 print:max-w-none print:p-0">
        <h1 className="text-2xl font-medium tracking-tight">Courses to take at {plan.college}</h1>
        <p className="mt-1 text-sm text-neutral-600">
          {plan.targets
            .map((target) => `${names[target.tag]}, ${target.major}${target.year === year ? "" : ` (${target.year})`}`)
            .join(" · ")}
          {` · ${year}`}
        </p>

        <SummaryBar flow={flow} gaps={openGaps(plan)} />

        {list.groups.map((group) => (
          <ListGroup key={group.subject} title={group.subject} aside={group.courseCount ? unitsText(group.units) : undefined}>
            {group.rows.map((row) => (
              <CourseListRow
                key={row.type === "course" ? row.code : row.id}
                row={row}
                level="required"
                context={context}
              />
            ))}
          </ListGroup>
        ))}

        {list.recommended.rows.length > 0 && (
          <ListGroup title="Recommended, not required" aside="Not in your total">
            {list.recommended.rows.map((row) => (
              <CourseListRow
                key={row.type === "course" ? row.code : row.id}
                row={row}
                level="recommended"
                context={context}
              />
            ))}
          </ListGroup>
        )}

        <NeedsReview plan={plan} names={names} />
        <NotOffered plan={plan} names={names} />
        <AssistNotes notes={list.notes} names={names} />

        <Button
          disabled={list.choicesLeft > 0}
          onClick={() => window.print()}
          className="no-print mt-6 w-full sm:hidden"
        >
          Print / save PDF
        </Button>

        <RoadmapSection college={plan.college} list={list} />

        <footer className="no-print mt-8 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2 text-sm text-neutral-600">
          <p>
            {kept
              ? "Your choices are saved in this browser only. A shared link opens this plan without them."
              : "This browser is blocking storage, so your choices won't be kept after you leave."}
          </p>
          <Button
            variant="ghost"
            className="min-h-8"
            onClick={() => {
              clear();
              flow.reset();
            }}
          >
            Clear my choices
          </Button>
        </footer>
      </main>
    </div>
  );
}
