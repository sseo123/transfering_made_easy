"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { PlanView } from "@/features/plan/PlanView";
import { rememberLastPlan } from "@/features/plan/useSelections";
import { plannerPlan } from "@/lib/api";
import { parsePlanSearch } from "@/lib/plan-address";
import { PlanData } from "@/lib/plan-model";
import { Notice } from "@/components/ui/Notice";

export function PlanScreen() {
  const params = useSearchParams();
  const inputs = useMemo(() => parsePlanSearch(params), [params]);
  const [plan, setPlan] = useState<PlanData | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!inputs) {
      setLoading(false);
      setError("This plan address is missing a college, year or major.");
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError("");
    plannerPlan(inputs)
      .then((data) => {
        if (cancelled) return;
        rememberLastPlan(inputs);
        setPlan(data as PlanData);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [inputs]);

  if (!inputs || error) {
    return (
      <main className="mx-auto max-w-xl px-6 py-16">
        <Notice tone="strong">{error || "This plan address is incomplete."}</Notice>
        <p className="mt-4 text-sm">
          <Link href="/" className="underline">
            Back to search
          </Link>
        </p>
      </main>
    );
  }

  if (loading || !plan) {
    return <p className="px-6 py-16 text-sm text-neutral-600">Loading your plan…</p>;
  }

  return <PlanView plan={plan} inputs={inputs} />;
}
