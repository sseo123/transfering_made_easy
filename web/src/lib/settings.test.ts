import { describe, expect, it } from "vitest";
import { collegeFeatures } from "./settings";

describe("collegeFeatures", () => {
  it.each(["Diablo Valley College", " diablo valley college ", "DVC"])("previews the roadmap for %j", (name) => {
    expect(collegeFeatures(name).roadmap).toBe("preview");
  });

  it.each(["Foothill College", "Los Medanos College", "Valley College", ""])("keeps the roadmap off for %j", (name) => {
    expect(collegeFeatures(name).roadmap).toBe("off");
  });
});
