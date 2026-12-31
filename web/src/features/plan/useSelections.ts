"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Card, Choices, PlanData } from "@/lib/plan-model";
import { browserStore, readJson, writeJson } from "@/lib/storage";
import {
  LAST_PLAN_KEY,
  SELECTIONS_KEY,
  Selections,
  applyPlanSelections,
  clearSelection,
  readSelections,
  selectOption,
} from "@/features/plan/selections";
import { PlanInputs } from "@/lib/plan-address";

export function useSelections(plan: PlanData | null) {
  const store = useMemo(() => browserStore("local"), []);
  const [selections, setSelections] = useState<Selections>({});
  const [choices, setChoices] = useState<Choices>({});
  const [dropped, setDropped] = useState<string[]>([]);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!plan) {
      setSelections({});
      setChoices({});
      setDropped([]);
      setReady(false);
      return;
    }
    const saved = readSelections(readJson<unknown>(store, SELECTIONS_KEY));
    const applied = applyPlanSelections(plan, saved);
    setSelections(applied.selections);
    setChoices(applied.choices);
    setDropped(applied.dropped);
    if (applied.dropped.length) writeJson(store, SELECTIONS_KEY, applied.selections);
    setReady(true);
  }, [plan, store]);

  const persist = useCallback(
    (next: Selections) => {
      writeJson(store, SELECTIONS_KEY, next);
    },
    [store],
  );

  const choose = useCallback(
    (card: Card, index: number) => {
      if (!plan) return;
      setSelections((current) => {
        const already = current[card.members[0]?.id];
        const same =
          already &&
          card.options[index] &&
          [...already].sort().join("|") === [...card.options[index]].sort().join("|");
        const next = same ? clearSelection(current, card) : selectOption(current, card, index);
        persist(next);
        const applied = applyPlanSelections(plan, next);
        setChoices(applied.choices);
        return next;
      });
    },
    [persist, plan],
  );

  const clear = useCallback(() => {
    store.remove(SELECTIONS_KEY);
    store.remove(LAST_PLAN_KEY);
    setSelections({});
    setChoices({});
    setDropped([]);
  }, [store]);

  return {
    choices,
    selections,
    dropped,
    ready,
    storageAvailable: store.available,
    choose,
    clear,
  };
}

export function rememberLastPlan(inputs: PlanInputs) {
  writeJson(browserStore("local"), LAST_PLAN_KEY, inputs);
}

export function readLastPlan(): PlanInputs | null {
  return readJson<PlanInputs>(browserStore("local"), LAST_PLAN_KEY);
}

export function clearLastPlan() {
  const store = browserStore("local");
  store.remove(SELECTIONS_KEY);
  store.remove(LAST_PLAN_KEY);
}

export type { Selections };
