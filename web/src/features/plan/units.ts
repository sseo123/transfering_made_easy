import { unitBounds, type PlanData } from "@/lib/plan-model";

/** Some courses are worth a range ("3-4"), so every total is a range too. */
export type Units = { low: number; high: number };

export function unitsText({ low, high }: Units): string {
  const amount = low === high ? `${low}` : `${low}\u2013${high}`;
  return `${amount} ${low === 1 && high === 1 ? "unit" : "units"}`;
}

const tidy = (value: number) => Math.round(value * 100) / 100;

export function sumUnits(plan: PlanData, codes: Iterable<string>): Units {
  let low = 0;
  let high = 0;
  for (const code of codes) {
    const [min, max] = unitBounds(plan.courses[code]?.units ?? "");
    low += min;
    high += max;
  }
  return { low: tidy(low), high: tidy(high) };
}
