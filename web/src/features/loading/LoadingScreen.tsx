"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import type { PlanTarget } from "@/lib/plan-address";
import styles from "./loading.module.css";
import { longWaitNote, readyCount, type LoadingSchool } from "./loading-schools";
import { SchoolLines } from "./SchoolLines";

const LONG_WAIT_MS = 4000;

type Props = {
  schools: LoadingSchool[];
  /** False when the API can't report on each school. */
  reported: boolean;
  merging: boolean;
  editHref: string;
  onRetry: (target: PlanTarget) => void;
  onContinueWithout: (target: PlanTarget) => void;
};

function FailedSchool({ school, onRetry, onContinueWithout }: { school: LoadingSchool; onRetry?: () => void; onContinueWithout?: () => void }) {
  return (
    <li className="border border-black px-4 py-3 text-left text-sm">
      <p>
        <span className="font-medium">We couldn&apos;t get {school.name}.</span>{" "}
        <span className="text-neutral-600">{school.message}</span>
      </p>
      {(onRetry || onContinueWithout) && (
        <div className="mt-3 flex flex-wrap gap-2">
          {onRetry && (
            <Button className="min-h-11" onClick={onRetry} aria-label={`Try ${school.name} again`}>
              Try again
            </Button>
          )}
          {onContinueWithout && (
            <Button variant="secondary" className="min-h-11" onClick={onContinueWithout}>
              Continue without {school.name}
            </Button>
          )}
        </div>
      )}
    </li>
  );
}

export function LoadingScreen({ schools, reported, merging, editHref, onRetry, onContinueWithout }: Props) {
  const heading = useRef<HTMLHeadingElement>(null);
  const [long, setLong] = useState(false);
  const failed = schools.filter(({ state }) => state === "failed");

  useEffect(() => {
    const timer = setTimeout(() => setLong(true), LONG_WAIT_MS);
    return () => clearTimeout(timer);
  }, []);

  /** The button just used disappears, so keep the keyboard's place on this screen. */
  const andKeepFocus = (act: (target: PlanTarget) => void, target: PlanTarget) => () => {
    heading.current?.focus();
    act(target);
  };

  return (
    <main className={`${styles.screen} mx-auto flex min-h-svh max-w-2xl flex-col items-center justify-center px-4 py-10`}>
      <h1
        ref={heading}
        tabIndex={-1}
        className={`${merging ? styles.fading : ""} mb-10 text-center text-2xl font-medium tracking-tight outline-none`}
      >
        Building your course list
      </h1>
      <SchoolLines schools={schools} merging={merging} />
      {merging && <div aria-hidden className={styles.seam} />}
      <div className={`${merging ? styles.fading : ""} mt-4 w-full text-center`}>
        <p aria-hidden className="text-sm">
          {readyCount(schools)}
        </p>
        <p role="status" className="mt-1 min-h-10 text-sm text-neutral-600">
          {long && longWaitNote(schools, reported)}
        </p>
        {failed.length > 0 && (
          <ul className="mb-6 mt-2 space-y-3">
            {failed.map((school) => (
              <FailedSchool
                key={school.target.university_id}
                school={school}
                onRetry={school.canRetry ? andKeepFocus(onRetry, school.target) : undefined}
                onContinueWithout={schools.length > 1 ? andKeepFocus(onContinueWithout, school.target) : undefined}
              />
            ))}
          </ul>
        )}
        <Link href={editHref} className="inline-block py-2 text-sm text-neutral-600 underline underline-offset-2">
          Edit search
        </Link>
      </div>
    </main>
  );
}

/** Wraps what was being waited for. `animate` opens it out of the merged line. */
export function OpenFromLine({ animate, children }: { animate: boolean; children: React.ReactNode }) {
  return <div className={animate ? styles.opened : undefined}>{children}</div>;
}
