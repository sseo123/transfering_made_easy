import { describe, expect, it } from "vitest";
import type { Download } from "@/lib/api";
import { loadingSchools, longWaitNote, progressSentence, readyCount } from "./loading-schools";

const targets = [79, 117, 89].map((university_id) => ({ university_id, major_key: `major-${university_id}` }));
const names = new Map([[79, "UC Berkeley"], [117, "UC Los Angeles"], [89, "UC Davis"]]);

function schools(states: Download["state"][] | null, finished = false) {
  const downloads =
    states?.map((state, index) => ({ ...targets[index], state, message: "", can_retry: false })) ?? null;
  return loadingSchools(targets.slice(0, states?.length ?? 3), { downloads, reported: Boolean(states), finished, names });
}

describe("loadingSchools", () => {
  it("follows each school's own download", () => {
    expect(schools(["ready", "not-started", "failed"]).map(({ state }) => state)).toEqual(["ready", "waiting", "failed"]);
  });

  it("moves every line together when the API can't report on each school", () => {
    expect(schools(null).map(({ state }) => state)).toEqual(["downloading", "downloading", "downloading"]);
    expect(schools(null, true).map(({ state }) => state)).toEqual(["ready", "ready", "ready"]);
  });

  it("numbers a school until its name is known, and waits until the API answers", () => {
    const [, second] = loadingSchools(targets, { downloads: null, reported: true, finished: false, names: new Map() });
    expect(second).toMatchObject({ name: "University 2", state: "waiting" });
  });
});

describe("the words", () => {
  it("say everything the lines show", () => {
    expect(progressSentence(schools(["ready", "downloading", "failed"]))).toBe(
      "1 of 3 agreements ready. Getting UC Los Angeles. Couldn't get UC Davis.",
    );
    expect(progressSentence(schools(["ready", "waiting"]))).toBe("1 of 2 agreements ready.");
  });

  it("don't count a single school", () => {
    expect(readyCount(schools(["downloading"]))).toBe("Getting the agreement");
    expect(readyCount(schools(["ready"]))).toBe("Agreement ready");
    expect(progressSentence(schools(["downloading"]))).toBe("Getting UC Berkeley.");
    expect(progressSentence(schools(["failed"]))).toBe("Couldn't get UC Berkeley.");
  });

  it("say the student is first only when the API reported a new download", () => {
    expect(longWaitNote(schools(["ready", "downloading"]), true)).toContain("first to ask for UC Los Angeles");
    expect(longWaitNote(schools(["downloading", "downloading"]), true)).toContain("first to ask for these");
    expect(longWaitNote(schools(null), false)).not.toContain("first");
    expect(longWaitNote(schools(["ready", "failed"]), true)).toBe("");
  });
});
