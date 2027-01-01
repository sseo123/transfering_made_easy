/** Browser calls stay on this origin. The Next.js route talks to the Python API. */
import { targetAddress, type PlanInputs, type PlanTarget } from "@/lib/plan-address";
import type { PlanData } from "@/lib/plan-model";

export class RequestError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export async function readJson(url: string, init?: RequestInit) {
  const response = await fetch(url, init);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new RequestError(body.message || "Request failed.", response.status);
  return body;
}

export function plannerGet(path: string) {
  return readJson(`/api/planner/${path}`);
}

function plannerPost(path: string, body: unknown) {
  return readJson(`/api/planner/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function plannerPlan(inputs: PlanInputs): Promise<PlanData> {
  return plannerPost("plan", inputs);
}

/** One university's agreement, on its way from ASSIST to the saved copies. */
export type Download = PlanTarget & {
  state: "not-started" | "waiting" | "downloading" | "ready" | "failed";
  /** Why it failed, in words for the student. */
  message: string;
  can_retry: boolean;
};

/** Starts what isn't saved yet and retries what failed. Answers at once. */
export async function startDownloads(inputs: PlanInputs): Promise<Download[]> {
  return (await plannerPost("downloads", inputs)).downloads;
}

export async function checkDownloads({ college_id, year_id, targets }: PlanInputs): Promise<Download[]> {
  const params = new URLSearchParams({ college_id: String(college_id), year_id: String(year_id) });
  for (const target of targets) params.append("to", targetAddress(target));
  return (await plannerGet(`downloads?${params}`)).downloads;
}
