import type { Download } from "@/lib/api";
import { limitedGroup, nameList, tryAgainAt } from "@/lib/limits";
import type { PlanTarget } from "@/lib/plan-address";

/** One line on the loading screen. */
export type LoadingSchool = {
  target: PlanTarget;
  name: string;
  state: "waiting" | "downloading" | "ready" | "failed";
  message: string;
  canRetry: boolean;
  /** Set when a limit is why it failed: the moment it can be tried again. */
  retryAt: number | null;
};

type Progress = {
  downloads: Download[] | null;
  reported: boolean;
  finished: boolean;
  names: Map<number, string>;
};

export function loadingSchools(targets: PlanTarget[], { downloads, reported, finished, names }: Progress): LoadingSchool[] {
  return targets.map((target, index) => {
    const download = downloads?.find(({ university_id }) => university_id === target.university_id);
    // Without a report, the plan request gets every school at once, so they all move until it answers.
    const state = finished ? "ready" : reported ? (download?.state ?? "waiting") : "downloading";
    return {
      target,
      name: names.get(target.university_id) ?? `University ${index + 1}`,
      state: state === "not-started" ? "waiting" : state,
      message: download?.message ?? "",
      canRetry: download?.can_retry ?? false,
      retryAt: download?.retryAt ?? null,
    };
  });
}

const STATE_WORDS: Record<LoadingSchool["state"], string> = {
  waiting: "Waiting",
  downloading: "Getting",
  ready: "Ready",
  failed: "Failed",
};

export const stateWord = ({ state, retryAt }: LoadingSchool) => (retryAt ? "Not yet" : STATE_WORDS[state]);

const ONE_SCHOOL_WORDS: Record<LoadingSchool["state"], string> = {
  waiting: "Getting the agreement",
  downloading: "Getting the agreement",
  ready: "Agreement ready",
  failed: "",
};

export function readyCount(schools: LoadingSchool[]) {
  if (schools.length === 1) return ONE_SCHOOL_WORDS[schools[0].state];
  const ready = schools.filter(({ state }) => state === "ready").length;
  return `${ready} of ${schools.length} agreements ready`;
}

/** The whole picture in words, for people who can't see the lines. */
export function progressSentence(schools: LoadingSchool[]) {
  const getting = nameList(schools.filter(({ state }) => state === "downloading"));
  const failed = nameList(schools.filter(({ state }) => state === "failed"));
  const limited = limitedGroup(schools);
  const alone = schools.length === 1 && (getting || failed);
  return [
    ...(alone ? [] : [`${readyCount(schools)}.`]),
    ...(getting ? [`Getting ${getting}.`] : []),
    ...(failed ? [`Couldn't get ${failed}.`] : []),
    ...(limited ? [limited.message, tryAgainAt(limited.retryAt)] : []),
  ].join(" ");
}

/** Said once a wait gets long. `reported` is false when the API can't tell which schools are new. */
export function longWaitNote(schools: LoadingSchool[], reported: boolean) {
  const moving = schools.filter(({ state }) => state === "downloading");
  if (!moving.length) return "";
  if (!reported) return "Still working on it. This can take a little while.";
  return moving.length === 1
    ? `You're the first to ask for ${moving[0].name}, so we're getting it from ASSIST.`
    : "You're the first to ask for these, so we're getting them from ASSIST.";
}
