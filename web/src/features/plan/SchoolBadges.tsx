import { Badge } from "@/components/ui/Badge";
import type { Level, SchoolUse } from "./course-list";

/** Only a school that differs from its group is spelled out, so the usual case stays quiet. */
export function SchoolBadges({
  schools, names, level,
}: {
  schools: SchoolUse[];
  names: Record<string, string>;
  level: Level;
}) {
  return (
    <span className="flex flex-wrap gap-1 sm:max-w-[50%] sm:shrink-0 sm:justify-end">
      {schools.map((school) => (
        <Badge key={school.tag} tone="soft">
          {names[school.tag]}
          {school.level !== level && `: ${school.level}`}
        </Badge>
      ))}
    </span>
  );
}
