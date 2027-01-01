"use client";

import { useEffect, useState } from "react";
import { plannerGet } from "@/lib/api";
import type { PlanInputs } from "@/lib/plan-address";
import { shortSchool } from "@/lib/plan-model";

/** University names by id. A plan's address holds only ids. `wanted` skips the request when nothing shows them. */
export function useSchoolNames({ college_id, year_id }: PlanInputs, wanted: boolean): Map<number, string> {
  const [names, setNames] = useState<Map<number, string>>(new Map());

  useEffect(() => {
    if (!wanted) return;
    let cancelled = false;
    plannerGet(`universities?college_id=${college_id}&year_id=${year_id}`)
      .then(({ universities }: { universities: { id: number; name: string }[] }) => {
        if (!cancelled) setNames(new Map(universities.map(({ id, name }) => [id, shortSchool(name)])));
      })
      .catch(() => {}); // The screen says "University 1" instead.
    return () => {
      cancelled = true;
    };
  }, [college_id, year_id, wanted]);

  return names;
}
