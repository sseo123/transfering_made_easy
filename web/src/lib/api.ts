/** Browser calls stay on this origin. The Next.js route talks to the Python API. */

export async function readJson(url: string, init?: RequestInit) {
  const response = await fetch(url, init);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.message || "Request failed.");
  return body;
}

export function plannerGet(path: string) {
  return readJson(`/api/planner/${path}`);
}

export function plannerPlan(inputs: unknown) {
  return readJson("/api/planner/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(inputs),
  });
}
