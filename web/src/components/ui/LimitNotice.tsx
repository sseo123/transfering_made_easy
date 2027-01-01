import { tryAgainAt, type LimitedGroup } from "@/lib/limits";

/** Why some schools can't be downloaded yet, and when they can. Buttons go in `children`. */
export function LimitNotice({ group, children }: { group: LimitedGroup; children?: React.ReactNode }) {
  return (
    <div className="border border-black px-4 py-3 text-left text-sm leading-6">
      <p className="font-medium">We can&apos;t get {group.names} yet.</p>
      <p className="mt-1 text-neutral-600">
        {group.message} <span className="font-medium text-black">{tryAgainAt(group.retryAt)}</span> Plans you&apos;ve
        already opened still work.
      </p>
      {children && <div className="mt-3 flex flex-wrap gap-2">{children}</div>}
    </div>
  );
}
