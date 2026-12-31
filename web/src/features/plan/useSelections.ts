"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Card, Choices, PlanData } from "@/lib/plan-model";
import { browserStore, readJson, writeJson } from "@/lib/storage";
import {
  LAST_PLAN_KEY,
  SELECTIONS_KEY,
  SavedChoice,
  SavedSelections,
  applySavedChoices,
  choicesFromCards,
} from "@/features/plan/selections";
import { PlanInputs } from "@/lib/plan-address";

export function useSelections(plan: PlanData | null) {
  const store = useMemo(() => browserStore("local"), []);
  const [choices, setChoices] = useState<Choices>({});
  const [dropped, setDropped] = useState<string[]>([]);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!plan) {
      setChoices({});
      setDropped([]);
      setReady(false);
      return;
    }
    const saved = readJson<SavedSelections>(store, SELECTIONS_KEY);
    const applied = applySavedChoices(plan, saved?.choices || []);
    setChoices(applied.choices);
    setDropped(applied.dropped);
    setReady(true);
  }, [plan, store]);

  const persist = useCallback(
    (next: Choices, currentPlan: PlanData) => {
      const payload: SavedSelections = { choices: choicesFromCards(currentPlan, next) };
      writeJson(store, SELECTIONS_KEY, payload);
    },
    [store],
  );

  const choose = useCallback(
    (card: Card, index: number) => {
      if (!plan) return;
      setChoices((current) => {
        const key = String(card.number);
        const next = { ...current };
        if (next[key] === index) delete next[key];
        else next[key] = index;
        persist(next, plan);
        return next;
      });
    },
    [persist, plan],
  );

  const clear = useCallback(() => {
    store.remove(SELECTIONS_KEY);
    store.remove(LAST_PLAN_KEY);
    setChoices({});
    setDropped([]);
  }, [store]);

  return {
    choices,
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

export type { SavedChoice };
