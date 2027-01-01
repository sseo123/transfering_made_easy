"use client";

import { useState } from "react";
import type { PlanData } from "@/lib/plan-model";
import type { Choice, ChoiceOption } from "./course-list";
import { optionNotes } from "./notes";
import { coreCourses } from "./options";
import { unitsText } from "./units";

const FIRST_SHOWN = 8;

function searchText(plan: PlanData, option: ChoiceOption) {
  return option.codes.map((code) => `${code} ${plan.courses[code]?.title ?? ""}`).join(" ").toLowerCase();
}

export function ChoicePanel({
  id, plan, choice, names, onPick, onClear, onClose,
}: {
  id: string;
  plan: PlanData;
  choice: Choice;
  names: Record<string, string>;
  onPick: (index: number) => void;
  onClear: () => void;
  onClose: () => void;
}) {
  const long = choice.options.length > FIRST_SHOWN;
  const [query, setQuery] = useState("");
  const [showAll, setShowAll] = useState((choice.selected ?? 0) >= FIRST_SHOWN);

  const core = coreCourses(choice.card);
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const matches = choice.options
    .map((option, index) => ({ option, index }))
    .filter(({ option }) => words.every((word) => searchText(plan, option).includes(word)));
  const shown = showAll || words.length ? matches : matches.slice(0, FIRST_SHOWN);

  return (
    <div
      id={id}
      role="group"
      aria-label={`Options for ${choice.title}`}
      className="border-t border-neutral-200 bg-neutral-50 px-4 py-4 sm:px-5 print:hidden"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-sm text-neutral-600">
        <p>
          Pick one.
          {core.length > 0 && ` You also take ${core.join(" and ")}, already on your list.`}
        </p>
        {choice.state === "chosen" && (
          <button type="button" onClick={onClear} className="min-h-8 underline underline-offset-2">
            Clear choice
          </button>
        )}
      </div>

      {long && (
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Escape" || !query) return;
            event.stopPropagation();
            setQuery("");
          }}
          aria-label={`Search options for ${choice.title}`}
          placeholder={`Search ${choice.options.length} options by code or title`}
          className="mt-3 w-full border border-neutral-300 bg-white px-3 py-2.5 text-base sm:text-sm"
        />
      )}

      <ul className="mt-3 space-y-2">
        {shown.map(({ option, index }) => {
          const extra = option.newCourses.length ? option.newCourses : option.codes;
          const listed = option.alreadyListed.filter((code) => !core.includes(code) && !extra.includes(code));
          const notes = optionNotes(plan, choice.card, option.codes).filter((note) =>
            note.codes.some((code) => !core.includes(code)),
          );
          const active = choice.selected === index;
          return (
            <li key={index}>
              <button
                type="button"
                aria-pressed={active}
                onClick={(event) => {
                  // The next choice opens under the pointer, so a double click would pick there too.
                  if (event.detail < 2) onPick(index);
                }}
                className={`flex min-h-11 w-full items-start gap-3 border bg-white px-3 py-2.5 text-left text-sm hover:border-black ${
                  active ? "border-black" : "border-neutral-300"
                }`}
              >
                <span
                  aria-hidden
                  className={`mt-0.5 flex size-4 shrink-0 items-center justify-center rounded-full border text-[10px] ${
                    active ? "border-black bg-black text-white" : "border-neutral-500"
                  }`}
                >
                  {active && "✓"}
                </span>
                <span className="min-w-0 flex-1">
                  {extra.map((code, place) => (
                    <span key={code}>
                      {place > 0 && " and "}
                      <span className="font-semibold">{code}</span>{" "}
                      <span className="text-neutral-600">{plan.courses[code]?.title}</span>
                    </span>
                  ))}
                  {listed.length > 0 && (
                    <span className="block text-neutral-600">with {listed.join(" and ")}, already on your list</span>
                  )}
                  {notes.map((note) => (
                    <span key={note.tag + note.text} className="mt-1 block text-xs text-neutral-600">
                      {names[note.tag]}
                      {option.codes.length > 1 && `, ${note.codes.join(" and ")}`}: {note.text}
                    </span>
                  ))}
                </span>
                <span className="shrink-0 text-neutral-600">
                  {option.newCourses.length
                    ? unitsText(option.newUnits)
                    : choice.state === "covered"
                      ? "Covers this now"
                      : "On your list"}
                </span>
              </button>
            </li>
          );
        })}
      </ul>

      {!matches.length && <p className="mt-3 text-sm text-neutral-600">No options match “{query}”.</p>}
      <div className="mt-3 flex gap-5 text-sm">
        {shown.length < matches.length && (
          <button type="button" onClick={() => setShowAll(true)} className="min-h-8 underline underline-offset-2">
            Show all {matches.length}
          </button>
        )}
        <button type="button" onClick={onClose} className="min-h-8 text-neutral-600 underline underline-offset-2">
          Close
        </button>
      </div>
    </div>
  );
}
