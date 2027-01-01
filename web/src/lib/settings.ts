/**
 * Tells one visitor's downloads from another's. A limit looks back an hour at
 * most, so a day is long enough. The limits themselves are in api/settings.py.
 */
export const VISITOR_COOKIE = { name: "transferly_visitor", maxAgeSeconds: 24 * 60 * 60 };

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
