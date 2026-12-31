import type { Member, PlanData } from "@/lib/plan-model";
import { ListGroup } from "./ListGroup";

export const NOT_OFFERED_ID = "not-offered";
export const NEEDS_REVIEW_ID = "check-on-assist";

const NOTHING_TO_ADD = /^no course articulated$/i;

function universityCourses(member: Member) {
  return member.sections
    .flatMap((section) => section.rows)
    .map((row) => {
      const titles = row.receiving_courses.map((course) => course.title).filter(Boolean);
      return { code: row.receiving, title: titles.join(" and "), sending: row.sending };
    });
}

type Props = { plan: PlanData; names: Record<string, string> };

function AssistLink({ plan, tag }: { plan: PlanData; tag: string }) {
  const url = plan.targets.find((target) => target.tag === tag)?.url;
  if (!url) return null;
  return (
    <a href={url} target="_blank" rel="noreferrer" className="shrink-0 text-sm underline underline-offset-2">
      See on ASSIST
    </a>
  );
}

const levelText = (member: Member, names: Record<string, string>) =>
  `${member.level === "recommended" ? "Recommended" : "Required"} by ${names[member.tag]}`;

/** University courses no course at this college stands in for. */
export function NotOffered({ plan, names }: Props) {
  if (!plan.unavailable.length) return null;
  // Required ones hold a transfer up, so they come first.
  const members = [...plan.unavailable].sort(
    (a, b) => Number(a.level === "recommended") - Number(b.level === "recommended"),
  );
  return (
    <ListGroup
      id={NOT_OFFERED_ID}
      title={`Not offered at ${plan.college}`}
      intro="No course here matches these. Ask the university how to complete them."
    >
      {members.map((member) => {
        const rows = universityCourses(member);
        return (
          <li key={member.id} className="px-4 py-3 sm:px-5 print:break-inside-avoid">
            <div className="flex flex-col gap-x-4 gap-y-1 sm:flex-row sm:items-baseline sm:justify-between">
              <div>
                {rows.length !== 1 && <p className="font-semibold">{member.label}</p>}
                {rows.map((row) => (
                  <p key={row.code}>
                    <span className="font-semibold">{row.code}</span>{" "}
                    <span className="text-neutral-600">{row.title}</span>
                    {row.sending && !NOTHING_TO_ADD.test(row.sending) && (
                      <span className="block text-sm text-neutral-600">{row.sending}</span>
                    )}
                  </p>
                ))}
                <p className="text-sm text-neutral-600">{levelText(member, names)}</p>
              </div>
              <AssistLink plan={plan} tag={member.tag} />
            </div>
          </li>
        );
      })}
    </ListGroup>
  );
}

/** Rules the planner would not guess at, shown the way ASSIST lays them out. */
export function NeedsReview({ plan, names }: Props) {
  if (!plan.review.length) return null;
  return (
    <ListGroup
      id={NEEDS_REVIEW_ID}
      title="Check these on ASSIST"
      intro="We couldn't work these out for you, so they aren't in your list or total. Read the original."
    >
      {plan.review.map((member) => (
        <li key={member.id} className="px-4 py-3 sm:px-5 print:break-inside-avoid">
          <div className="flex flex-col gap-x-4 gap-y-1 sm:flex-row sm:items-baseline sm:justify-between">
            <div>
              <p className="font-semibold">{member.instruction || member.label}</p>
              <p className="text-sm text-neutral-600">
                {levelText(member, names)}
                {member.review_reason && ` · ${member.review_reason}`}
              </p>
            </div>
            <AssistLink plan={plan} tag={member.tag} />
          </div>
          <dl className="mt-2 grid gap-x-4 gap-y-1 text-sm sm:grid-cols-2">
            {universityCourses(member).map((row, index) => (
              <div key={index} className="contents">
                <dt>
                  {row.code} <span className="text-neutral-600">{row.title}</span>
                </dt>
                <dd className="mb-1 text-neutral-600 sm:mb-0">{row.sending}</dd>
              </div>
            ))}
          </dl>
        </li>
      ))}
    </ListGroup>
  );
}
