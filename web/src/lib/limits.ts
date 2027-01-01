const MINUTE_MS = 60_000;

/** The moment a limit lets the student try again, from the API's seconds. Their clock may differ from the API's. */
export function retryMoment(seconds: number | null | undefined, now = Date.now()): number | null {
  return seconds ? now + seconds * 1000 : null;
}

/** "Try again at 3:45 PM.", in their own time zone and never too early. */
export function tryAgainAt(retryAt: number) {
  const time = new Date(Math.ceil(retryAt / MINUTE_MS) * MINUTE_MS);
  return `Try again at ${time.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}.`;
}

const listOf = new Intl.ListFormat("en", { type: "conjunction" });

export const nameList = (schools: { name: string }[]) => listOf.format(schools.map(({ name }) => name));

type MaybeLimited = { name: string; message: string; retryAt: number | null };

export type LimitedGroup<School extends MaybeLimited = MaybeLimited> = {
  schools: School[];
  names: string;
  message: string;
  retryAt: number;
};

/**
 * Schools a limit is holding back, as one group: they share a reason and can
 * all be had once the last of them can. Null when there are none.
 */
export function limitedGroup<School extends MaybeLimited>(schools: School[]): LimitedGroup<School> | null {
  const limited = schools.filter(({ retryAt }) => retryAt);
  if (!limited.length) return null;
  return {
    schools: limited,
    names: nameList(limited),
    message: limited[0].message,
    retryAt: Math.max(...limited.map(({ retryAt }) => retryAt ?? 0)),
  };
}
