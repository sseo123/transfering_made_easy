"use client";

import { useCallback, useEffect, useState } from "react";
import { plannerPlan, problemText, type Download } from "@/lib/api";
import type { PlanInputs, PlanTarget } from "@/lib/plan-address";
import type { PlanData } from "@/lib/plan-model";
import { followDownloads } from "./follow-downloads";

type Progress = {
  inputs: PlanInputs;
  /** Null until the API answers. */
  downloads: Download[] | null;
  /** False once an older API turns out not to report on each school. */
  reported: boolean;
  plan: PlanData | null;
  /** Something that stops the whole plan. One school failing is in `downloads` instead. */
  problem: string;
};

const nothingYet = (inputs: PlanInputs): Progress => ({
  inputs, downloads: null, reported: true, plan: null, problem: "",
});

const same = (a: PlanTarget, b: PlanTarget) => a.university_id === b.university_id && a.major_key === b.major_key;

/** Downloads what a plan needs, reports on each school, then builds the plan. */
export function usePlanRequest(inputs: PlanInputs) {
  const [saved, setSaved] = useState<Progress>(() => nothingYet(inputs));
  const [attempt, setAttempt] = useState<{ inputs: PlanInputs; only?: PlanTarget[] }>({ inputs });
  // A new address starts over, without showing the old plan for a moment.
  const progress = saved.inputs === inputs ? saved : nothingYet(inputs);

  useEffect(() => {
    const stop = new AbortController();
    const update = (change: Partial<Progress>) => {
      if (stop.signal.aborted) return;
      setSaved((current) => ({ ...(current.inputs === inputs ? current : nothingYet(inputs)), ...change }));
    };

    async function run() {
      const downloads = await followDownloads(inputs, {
        only: attempt.inputs === inputs ? attempt.only : undefined,
        onChange: (next) => update({ downloads: next }),
        signal: stop.signal,
      });
      if (!downloads) update({ reported: false });
      // A failed school waits for the student to retry it or go on without it.
      if (stop.signal.aborted || downloads?.some(({ state }) => state === "failed")) return;
      update({ plan: await plannerPlan(inputs) });
    }

    run().catch((error) => update({ problem: problemText(error) }));
    return () => stop.abort();
  }, [inputs, attempt]);

  /** Tries some failed schools again, or everything. */
  const retry = useCallback(
    (only?: PlanTarget[]) => {
      setSaved((current) => ({
        ...nothingYet(inputs),
        downloads:
          current.downloads?.map((item) =>
            only?.some((target) => same(item, target)) ? { ...item, state: "waiting", retryAt: null } : item,
          ) ?? null,
      }));
      setAttempt({ inputs, only });
    },
    [inputs],
  );

  return { ...progress, retry };
}
