import { Button } from "@/components/ui/Button";
import type { ChoiceFlow } from "./useChoiceFlow";

function Figure({ value, label }: { value: string; label: string }) {
  return (
    <p className="whitespace-nowrap">
      <span className="text-2xl font-semibold tracking-tight sm:text-3xl">{value}</span>{" "}
      <span className="text-sm text-neutral-600">{label}</span>
    </p>
  );
}

/** Stays at the top while the list scrolls. `gaps` is what choosing can't settle. */
export function SummaryBar({ flow, gaps }: { flow: ChoiceFlow; gaps: { text: string; href: string }[] }) {
  const { courseCount, units, choicesLeft } = flow.list;
  const done = choicesLeft === 0;
  return (
    <div className="sticky top-0 z-10 mt-4 border border-neutral-300 bg-white px-4 py-3 sm:px-5 print:static">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1">
        <div className="flex items-baseline gap-5">
          <Figure value={`${courseCount}`} label={courseCount === 1 ? "course" : "courses"} />
          <Figure
            value={units.low === units.high ? `${units.low}` : `${units.low}–${units.high}`}
            label={done ? "units" : "units so far"}
          />
        </div>
        <div className="flex items-center gap-4">
          {done ? (
            <p className="text-sm font-medium">All choices made</p>
          ) : (
            <button
              type="button"
              onClick={flow.openNext}
              className="min-h-11 text-sm font-medium underline underline-offset-4"
            >
              {choicesLeft} {choicesLeft === 1 ? "choice" : "choices"} left
            </button>
          )}
          <Button
            disabled={!done}
            onClick={() => window.print()}
            className="hidden px-3 py-2 sm:block print:hidden"
          >
            Print / save PDF
          </Button>
        </div>
      </div>
      <div className={`text-sm text-neutral-600 print:hidden ${flow.message ? "mt-1" : ""}`}>
        <span role="status">{flow.message}</span>
        {flow.canUndo && (
          <button type="button" onClick={flow.undo} className="-my-2 ml-2 py-2 text-black underline underline-offset-2">
            Undo
          </button>
        )}
      </div>
      {done && gaps.length > 0 && (
        <p className="mt-1 text-sm">
          Still to sort out:{" "}
          {gaps.map((gap, index) => (
            <span key={gap.href}>
              {index > 0 && ", "}
              <a href={gap.href} className="underline underline-offset-2">
                {gap.text}
              </a>
            </span>
          ))}
        </p>
      )}
    </div>
  );
}
