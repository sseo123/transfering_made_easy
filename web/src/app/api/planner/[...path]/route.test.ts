import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { VISITOR_COOKIE } from "@/lib/settings";
import { GET, POST } from "./route";

const KNOWN = "0b0f7a52-3f0f-4c57-9d53-6a1f7c1f2a10";
const SECRET = "only-for-this-test";

const api = vi.fn<typeof fetch>();
const answers = (body: unknown, status = 200) => api.mockResolvedValue(Response.json(body, { status }));

function ask(path: string, { method = "GET", headers = {} as Record<string, string>, body = "" } = {}) {
  const request = new NextRequest(`http://localhost:3000/api/planner/${path}`, { method, headers, body: body || undefined });
  const route = path.split("?")[0].split("/").map(decodeURIComponent);
  return (method === "POST" ? POST : GET)(request, { params: Promise.resolve({ path: route }) });
}

const sent = () => new Headers(api.mock.lastCall?.[1]?.headers);

beforeEach(() => {
  vi.stubGlobal("fetch", api);
  vi.stubEnv("API_SHARED_SECRET", SECRET);
  vi.stubEnv("API_URL", "http://api.test");
  vi.stubEnv("VERCEL", "");
  answers({ ok: true });
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
  api.mockReset();
});

describe("allowed routes", () => {
  it("passes on the ones the website uses", async () => {
    expect((await ask("majors?college_id=114")).status).toBe(200);
    expect(api.mock.lastCall?.[0]).toBe("http://api.test/majors?college_id=114");
    await ask("plan", { method: "POST", body: '{"a":1}' });
    expect(api.mock.lastCall?.[1]).toMatchObject({ method: "POST", body: '{"a":1}' });
  });

  it("stops everything else before it reaches the API", async () => {
    for (const path of ["health", "docs", "openapi.json", "plan", "years/1", "years%2F..%2Fhealth", "..%2Fhealth", "Years"]) {
      expect((await ask(path)).status, path).toBe(404);
    }
    for (const path of ["years", "health"]) expect((await ask(path, { method: "POST", body: "{}" })).status).toBe(404);
    expect(api).not.toHaveBeenCalled();
  });
});

describe("who is asking", () => {
  it("gives a new visitor a random cookie, once", async () => {
    const cookie = (await ask("years")).cookies.get(VISITOR_COOKIE.name);
    expect(cookie).toMatchObject({ httpOnly: true, sameSite: "lax", maxAge: 86400 });
    expect(sent().get("X-Transferly-Visitor")).toBe(cookie?.value);

    const again = await ask("years", { headers: { Cookie: `${VISITOR_COOKIE.name}=${KNOWN}` } });
    expect(again.cookies.getAll()).toEqual([]);
    expect(sent().get("X-Transferly-Visitor")).toBe(KNOWN);
  });

  it("replaces a made-up cookie", async () => {
    await ask("years", { headers: { Cookie: `${VISITOR_COOKIE.name}=anything` } });
    expect(sent().get("X-Transferly-Visitor")).not.toBe("anything");
  });

  it("believes no address header off Vercel, and none of ours from a browser", async () => {
    const faked = {
      "X-Forwarded-For": "8.8.8.8", "X-Real-IP": "8.8.8.8", "X-Vercel-Forwarded-For": "8.8.8.8",
      "X-Transferly-Address": "8.8.8.8", "X-Transferly-Visitor": KNOWN, "X-Transferly-Secret": "guess",
    };
    await ask("years", { headers: faked });
    expect(JSON.stringify([...sent()])).not.toContain("8.8.8.8");
    expect(sent().get("X-Transferly-Visitor")).not.toBe(KNOWN);
    expect(sent().get("X-Transferly-Secret")).toBe(SECRET);
  });

  it("uses only Vercel's own header on Vercel", async () => {
    vi.stubEnv("VERCEL", "1");
    await ask("years", { headers: { "X-Forwarded-For": "8.8.8.8", "X-Vercel-Forwarded-For": "203.0.113.5" } });
    expect(sent().get("X-Transferly-Address")).toBe("203.0.113.5");
  });
});

describe("problems", () => {
  it("passes on a limit and when it ends", async () => {
    answers({ detail: { message: "Slow down.", retry_after: 42 } }, 429);
    const response = await ask("years");
    expect(response.status).toBe(429);
    expect(await response.json()).toEqual({ message: "Slow down.", retry_after: 42 });
  });

  it("doesn't tell the student about a wrong secret, or an API that is down", async () => {
    const logged = vi.spyOn(console, "error").mockImplementation(() => {});
    answers({ detail: { message: "Only the Transferly website can use this." } }, 401);
    const refused = await ask("years");
    api.mockRejectedValue(new TypeError("fetch failed"));
    const down = await ask("years");
    for (const response of [refused, down]) {
      expect(response.status).toBe(502);
      expect((await response.json()).message).toBe("The planner isn't available right now. Please try again in a few minutes.");
    }
    expect(JSON.stringify(logged.mock.calls)).not.toContain(SECRET);
  });
});
