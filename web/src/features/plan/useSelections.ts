"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { browserStore, readJson, writeJson } from "@/lib/storage";
import { LAST_PLAN_KEY, SELECTIONS_KEY, readSelections, type Selections } from "@/features/plan/selections";
import type { PlanInputs } from "@/lib/plan-address";

/**
 * The student's saved choices, for every plan they open in this browser.
 *
 * A choice that no longer fits stays saved. The list shows it as open, and it
 * works again if the school that changed it is taken out. Use this only in
 * components drawn after a plan loads: the server cannot read browser storage.
 */
export function useSelections() {
  const store = useMemo(() => browserStore("local"), []);
  const [selections, setSelections] = useState<Selections>(() => readSelections(readJson(store, SELECTIONS_KEY)));
  const [kept, setKept] = useState(store.available);

  // Another tab may be choosing too. Without this, the next save here would erase its choices.
  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key === SELECTIONS_KEY || event.key === null) {
        setSelections(readSelections(readJson(store, SELECTIONS_KEY)));
      }
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [store]);

  const save = useCallback(
    (next: Selections) => {
      setSelections(next);
      setKept(writeJson(store, SELECTIONS_KEY, next));
    },
    [store],
  );

  const clear = useCallback(() => {
    clearLastPlan();
    setSelections({});
  }, []);

  /** `kept` is false when the browser refuses to store choices. */
  return { selections, save, clear, kept };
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
