/** Server only. The one place that talks to the Python API. */
import type { Visitor } from "@/lib/visitor";

const UNAVAILABLE = "The planner isn't available right now. Please try again in a few minutes.";

export class PlannerError extends Error {
  constructor(
    message: string,
    readonly status: number,
    /** Seconds until a limit allows it. */
    readonly retryAfter?: number,
  ) {
    super(message);
  }
}

/** Nothing from the browser's own headers is passed on, so none of these can be faked. */
function plannerHeaders(visitor: Visitor) {
  return {
    "Content-Type": "application/json",
    "X-Transferly-Secret": process.env.API_SHARED_SECRET ?? "",
    "X-Transferly-Visitor": visitor.id,
    "X-Transferly-Address": visitor.address,
  };
}

export async function plannerFetch(path: string, visitor: Visitor, init?: { method: string; body?: string }) {
  const url = `${process.env.API_URL || "http://127.0.0.1:8000"}${path}`;
  let response: Response;
  try {
    response = await fetch(url, { ...init, cache: "no-store", headers: plannerHeaders(visitor) });
  } catch (error) {
    console.error("Could not reach the planner API:", error);
    throw new PlannerError(UNAVAILABLE, 502);
  }
  const body = await response.json().catch(() => ({}));
  if (response.ok) return body;
  if (response.status === 401) {
    console.error("The planner API refused the website. API_SHARED_SECRET must be the same on both.");
    throw new PlannerError(UNAVAILABLE, 502);
  }
  const detail = body?.detail;
  const message = typeof detail === "string" ? detail : detail?.message;
  throw new PlannerError(message || "The planner could not complete that request.", response.status, detail?.retry_after);
}
