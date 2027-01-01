import type { CourseList } from "@/features/plan/course-list";
import { collegeFeatures } from "@/lib/settings";
import { RoadmapPreview } from "./RoadmapPreview";

/** What the roadmap is given: the finished course list, never the planner's cards. The preview doesn't read `list`. */
export type RoadmapInput = { college: string; list: CourseList };

export function RoadmapSection({ college }: RoadmapInput) {
  if (collegeFeatures(college).roadmap !== "preview") return null;
  return (
    <div className="no-print">
      <RoadmapPreview />
    </div>
  );
}
