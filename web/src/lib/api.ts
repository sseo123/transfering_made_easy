/** Browser calls stay on this origin. The Next.js route talks to the Python API. */
import { retryMoment, tryAgainAt } from "@/lib/limits";
import { targetAddress, type PlanInputs, type PlanTarget } from "@/lib/plan-address";
import type { PlanData } from "@/lib/plan-model";

export class RequestError extends Error {
  constructor(
    message: string,
    readonly status: number,
    /** When a limit was reached, the moment it allows another try. */
    readonly retryAt: number | null = null,
  ) {
    super(message);
  }
}

/** What went wrong, and when to try again if a limit was the reason. */
export function problemText(error: unknown) {
  if (error instanceof RequestError && error.retryAt) return `${error.message} ${tryAgainAt(error.retryAt)}`;
  return error instanceof Error ? error.message : "Request failed.";
}

export async function readJson(url: string, init?: RequestInit) {
  const response = await fetch(url, init);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new RequestError(body.message || "Request failed.", response.status, retryMoment(body.retry_after));
  }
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
  /** Set when a limit is why it failed: the moment it can be tried again. */
  retryAt: number | null;
};

type DownloadAnswer = { downloads: (Omit<Download, "retryAt"> & { retry_after?: number | null })[] };

const readDownloads = ({ downloads }: DownloadAnswer): Download[] =>
  downloads.map(({ retry_after, ...download }) => ({ ...download, retryAt: retryMoment(retry_after) }));

/** The limits the search form shows. The API enforces them either way. */
export function plannerLimits(): Promise<{ max_universities?: number }> {
  return plannerGet("limits").catch(() => ({}));
}

/** Starts what isn't saved yet and retries what failed. Answers at once. */
export async function startDownloads(inputs: PlanInputs): Promise<Download[]> {
  return readDownloads(await plannerPost("downloads", inputs));
}

export async function checkDownloads({ college_id, year_id, targets }: PlanInputs): Promise<Download[]> {
  const params = new URLSearchParams({ college_id: String(college_id), year_id: String(year_id) });
  for (const target of targets) params.append("to", targetAddress(target));
  return readDownloads(await plannerGet(`downloads?${params}`));
}
