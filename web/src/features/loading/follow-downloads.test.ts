import { describe, expect, it, vi } from "vitest";
import { RequestError, type Download } from "@/lib/api";
import type { PlanInputs } from "@/lib/plan-address";
import { followDownloads } from "./follow-downloads";

const BERKELEY = { university_id: 79, major_key: "a" };
const DAVIS = { university_id: 89, major_key: "b" };
const inputs: PlanInputs = { college_id: 114, year_id: 77, targets: [BERKELEY, DAVIS] };

type State = Download["state"];

const report = (...states: State[]): Download[] =>
  inputs.targets.map((target, index) => ({ ...target, state: states[index], message: "", can_retry: false, retryAt: null }));

/** Plays back one answer per call. An Error is thrown instead. */
function playback(...answers: (Download[] | Error)[]) {
  return vi.fn(async (asked: PlanInputs) => {
    void asked;
    const answer = answers.shift();
    if (!answer) throw new Error("Asked too often.");
    if (answer instanceof Error) throw answer;
    return answer;
  });
}

function follow(start: ReturnType<typeof playback>, check: ReturnType<typeof playback>, only?: PlanInputs["targets"]) {
  const seen: State[][] = [];
  const result = followDownloads(inputs, {
    only,
    start,
    check,
    pause: async () => {},
    signal: new AbortController().signal,
    onChange: (downloads) => seen.push(downloads.map(({ state }) => state)),
  });
  return { result, seen };
}

describe("followDownloads", () => {
  it("asks once when everything is saved", async () => {
    const check = playback();
    const { result, seen } = follow(playback(report("ready", "ready")), check);
    expect(await result).toEqual(report("ready", "ready"));
    expect(seen).toEqual([["ready", "ready"]]);
    expect(check).not.toHaveBeenCalled();
  });

  it("reports each school until all are ready or failed", async () => {
    const { result, seen } = follow(
      playback(report("waiting", "waiting")),
      playback(report("downloading", "waiting"), report("ready", "downloading"), report("ready", "failed")),
    );
    expect((await result)?.map(({ state }) => state)).toEqual(["ready", "failed"]);
    expect(seen).toHaveLength(4);
  });

  it("starts only the school being retried, and keeps following the rest", async () => {
    const start = playback(report("waiting", "waiting").slice(1));
    const { result } = follow(start, playback(report("downloading", "waiting"), report("ready", "ready")), [DAVIS]);
    await result;
    expect(start.mock.calls[0][0].targets).toEqual([DAVIS]);
  });

  it("asks again for downloads the API forgot in a restart", async () => {
    const start = playback(report("downloading", "downloading"), report("waiting", "waiting").slice(1));
    const check = playback(report("ready", "not-started"), report("ready", "waiting"), report("ready", "ready"));
    await follow(start, check).result;
    expect(start.mock.calls[1][0].targets).toEqual([DAVIS]);
  });

  it("returns null when the API has no download routes", async () => {
    const { result, seen } = follow(playback(new RequestError("Not Found", 404)), playback());
    expect(await result).toBeNull();
    expect(seen).toEqual([]);
  });

  it("passes on any other problem with starting", async () => {
    await expect(follow(playback(new RequestError("Cache down", 502)), playback()).result).rejects.toThrow("Cache down");
  });

  it("rides out a few failed checks, then gives up", async () => {
    const lost = () => new Error("Lost connection");
    const brief = follow(playback(report("waiting", "waiting")), playback(lost(), lost(), report("ready", "ready")));
    expect((await brief.result)?.every(({ state }) => state === "ready")).toBe(true);

    const long = follow(playback(report("waiting", "waiting")), playback(...Array.from({ length: 20 }, lost)));
    await expect(long.result).rejects.toThrow("Lost connection");
  });
});
