/**
 * hidden   nothing drawn: the first moment of a wait, and any plan that arrives within it
 * lines    one line per university
 * merging  the lines become one
 * opened   the course list, opening out of that line
 */
export type LoadingStage = "hidden" | "lines" | "merging" | "opened";

export const SHOW_AFTER_MS = 400;
/** Lets the last line finish turning black. */
export const SETTLE_MS = 350;
export const MERGE_MS = 500;

/** Where to go next and when, or null to stay. */
export function nextStage(stage: LoadingStage, ready: boolean): { stage: LoadingStage; after: number } | null {
  if (ready) {
    if (stage === "lines") return { stage: "merging", after: SETTLE_MS };
    if (stage === "merging") return { stage: "opened", after: MERGE_MS };
    return null;
  }
  if (stage === "hidden") return { stage: "lines", after: SHOW_AFTER_MS };
  if (stage === "lines") return null;
  return { stage: "hidden", after: 0 };
}
