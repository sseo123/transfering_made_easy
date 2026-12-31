import { checkDownloads, RequestError, startDownloads, type Download } from "@/lib/api";
import type { PlanInputs, PlanTarget } from "@/lib/plan-address";

const CHECK_EVERY_MS = 500;
/** Checks that may fail in a row, so a short network drop or an API restart doesn't end the wait. */
const MISSES_ALLOWED = 12;

type Options = {
  /** Start (or retry) only this school. The others are followed as they are. */
  only?: PlanTarget;
  onChange: (downloads: Download[]) => void;
  signal: AbortSignal;
  start?: typeof startDownloads;
  check?: typeof checkDownloads;
  pause?: () => Promise<void>;
};

export const isMoving = ({ state }: Download) => state !== "ready" && state !== "failed";

const wait = () => new Promise<void>((resolve) => setTimeout(resolve, CHECK_EVERY_MS));

/**
 * Follows every school's download until each one is ready or failed. Returns
 * null when the API is too old to have background downloads.
 */
export async function followDownloads(
  inputs: PlanInputs,
  { only, onChange, signal, start = startDownloads, check = checkDownloads, pause = wait }: Options,
): Promise<Download[] | null> {
  const startThese = async (targets: PlanTarget[]) => {
    const answer = await start({ ...inputs, targets });
    return targets.length === inputs.targets.length ? answer : check(inputs);
  };

  let downloads: Download[];
  try {
    downloads = await startThese(only ? [only] : inputs.targets);
  } catch (error) {
    if (error instanceof RequestError && error.status === 404) return null;
    throw error;
  }

  let misses = 0;
  while (!signal.aborted) {
    onChange(downloads);
    if (!downloads.some(isMoving)) break;
    await pause();
    if (signal.aborted) break;
    try {
      downloads = await check(inputs);
      // The API forgets unfinished downloads when it restarts.
      const forgotten = downloads.filter(({ state }) => state === "not-started");
      if (forgotten.length) {
        downloads = await startThese(forgotten.map(({ university_id, major_key }) => ({ university_id, major_key })));
      }
      misses = 0;
    } catch (error) {
      misses += 1;
      if (misses > MISSES_ALLOWED) throw error;
    }
  }
  return downloads;
}
