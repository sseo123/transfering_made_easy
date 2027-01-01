"use client";

import { useEffect, useMemo } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { LoadingScreen, OpenFromLine } from "@/features/loading/LoadingScreen";
import { loadingSchools, progressSentence } from "@/features/loading/loading-schools";
import { useLoadingStage } from "@/features/loading/useLoadingStage";
import { usePlanRequest } from "@/features/loading/usePlanRequest";
import { useSchoolNames } from "@/features/loading/useSchoolNames";
import { PlanView } from "@/features/plan/PlanView";
import { rememberLastPlan } from "@/features/plan/useSelections";
import { parsePlanSearch, planHref, searchHref, type PlanInputs, type PlanTarget } from "@/lib/plan-address";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";

export function PlanScreen() {
  const params = useSearchParams();
  const inputs = useMemo(() => parsePlanSearch(params), [params]);
  if (!inputs) return <PlanProblem message="This plan address is missing a college, year or major." />;
  return <RequestedPlan inputs={inputs} />;
}

function PlanProblem({ message, inputs, onRetry }: { message: string; inputs?: PlanInputs; onRetry?: () => void }) {
  return (
    <main className="mx-auto max-w-xl px-6 py-16">
      <div role="alert">
        <Notice tone="strong">{message}</Notice>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-4 text-sm">
        {onRetry && <Button onClick={onRetry}>Try again</Button>}
        <Link href={searchHref(inputs)} className="underline">
          Back to search
        </Link>
      </div>
    </main>
  );
}

function RequestedPlan({ inputs }: { inputs: PlanInputs }) {
  const router = useRouter();
  const { plan, downloads, reported, problem, retry } = usePlanRequest(inputs);
  const stage = useLoadingStage(Boolean(plan));
  const loading = stage === "lines" || (stage === "merging" && Boolean(plan));
  const names = useSchoolNames(inputs, loading || Boolean(downloads?.some(({ state }) => state !== "ready")));
  const schools = loadingSchools(inputs.targets, { downloads, reported, finished: Boolean(plan), names });

  useEffect(() => {
    if (plan) rememberLastPlan(inputs);
  }, [plan, inputs]);

  function continueWithout(left: PlanTarget[]) {
    const leftIds = new Set(left.map(({ university_id }) => university_id));
    const targets = inputs.targets.filter(({ university_id }) => !leftIds.has(university_id));
    router.replace(planHref({ ...inputs, targets }));
  }

  if (problem) return <PlanProblem message={problem} inputs={inputs} onRetry={() => retry()} />;

  return (
    <>
      <p role="status" className="sr-only print:hidden">
        {loading && !plan && progressSentence(schools)}
        {plan && stage !== "hidden" && "Your course list is ready."}
      </p>
      {loading && (
        <LoadingScreen
          schools={schools}
          reported={reported}
          merging={stage === "merging"}
          editHref={searchHref(inputs)}
          onRetry={retry}
          onContinueWithout={continueWithout}
        />
      )}
      {plan && !loading && (
        <OpenFromLine animate={stage === "opened"}>
          <PlanView plan={plan} inputs={inputs} />
        </OpenFromLine>
      )}
    </>
  );
}
