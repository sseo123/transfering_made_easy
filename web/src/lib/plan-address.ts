/** Plan URLs hold the college, year and majors so refresh, bookmarks and back work. */

export type PlanTarget = {
  university_id: number;
  major_key: string;
};

export type PlanInputs = {
  college_id: number;
  year_id: number;
  targets: PlanTarget[];
};

function decodeTarget(value: string): PlanTarget | null {
  const split = value.indexOf(":");
  if (split <= 0) return null;
  const university_id = Number(value.slice(0, split));
  // URLSearchParams already decodes. decodeURIComponent still accepts older
  // links that encoded the slash in the ASSIST major key a second time.
  let major_key = value.slice(split + 1);
  try {
    major_key = decodeURIComponent(major_key);
  } catch {
    // Keep the raw value if it is not URI-encoded.
  }
  if (!Number.isInteger(university_id) || university_id <= 0 || !major_key) return null;
  return { university_id, major_key };
}

export function parsePlanSearch(params: URLSearchParams): PlanInputs | null {
  const college_id = Number(params.get("college"));
  const year_id = Number(params.get("year"));
  const targets = params
    .getAll("to")
    .map(decodeTarget)
    .filter((target): target is PlanTarget => Boolean(target));
  if (!Number.isInteger(college_id) || college_id <= 0) return null;
  if (!Number.isInteger(year_id) || year_id <= 0) return null;
  if (!targets.length) return null;
  if (new Set(targets.map((target) => target.university_id)).size !== targets.length) return null;
  return { college_id, year_id, targets };
}

export const targetAddress = (target: PlanTarget) => `${target.university_id}:${target.major_key}`;

export function planSearch(inputs: PlanInputs): string {
  const params = new URLSearchParams();
  params.set("college", String(inputs.college_id));
  params.set("year", String(inputs.year_id));
  for (const target of inputs.targets) params.append("to", targetAddress(target));
  return params.toString();
}

export function planHref(inputs: PlanInputs) {
  return `/plan?${planSearch(inputs)}`;
}

export function searchHref(inputs?: PlanInputs | null) {
  return inputs ? `/?${planSearch(inputs)}` : "/";
}

export function planKey(inputs: PlanInputs) {
  return planSearch(inputs);
}
