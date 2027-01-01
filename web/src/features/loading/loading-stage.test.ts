import { describe, expect, it } from "vitest";
import { nextStage, type LoadingStage } from "./loading-stage";

function path(from: LoadingStage, ready: boolean) {
  const stages: LoadingStage[] = [from];
  for (let step = nextStage(from, ready); step; step = nextStage(step.stage, ready)) stages.push(step.stage);
  return stages;
}

describe("nextStage", () => {
  it("shows the lines only after a short wait", () => {
    expect(nextStage("hidden", false)).toEqual({ stage: "lines", after: 400 });
    expect(path("hidden", false)).toEqual(["hidden", "lines"]);
  });

  it("never shows them for a plan that arrives in time", () => {
    expect(path("hidden", true)).toEqual(["hidden"]);
  });

  it("merges for half a second, then opens the list", () => {
    expect(path("lines", true)).toEqual(["lines", "merging", "opened"]);
    expect(nextStage("merging", true)?.after).toBe(500);
  });

  it("starts over when another plan is asked for", () => {
    expect(path("opened", false)).toEqual(["opened", "hidden", "lines"]);
    expect(path("lines", false)).toEqual(["lines"]);
  });
});
