/** College-level feature flags. Roadmap stays a preview until that work starts. */

export type RoadmapMode = "off" | "preview" | "on";

export type CollegeFeatures = {
  roadmap: RoadmapMode;
};

const DVC_NAMES = ["diablo valley college", "dvc"];

export function collegeFeatures(collegeName: string): CollegeFeatures {
  const name = collegeName.trim().toLowerCase();
  if (DVC_NAMES.includes(name)) return { roadmap: "preview" };
  return { roadmap: "off" };
}
