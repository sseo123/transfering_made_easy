"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { APP_NAME } from "@/lib/app";
import { Combobox } from "@/components/ui/Combobox";
import { Button } from "@/components/ui/Button";
import { Section } from "@/components/ui/Section";
import { LimitNotice } from "@/components/ui/LimitNotice";
import { Notice } from "@/components/ui/Notice";
import { limitedGroup } from "@/lib/limits";
import { parsePlanSearch, planHref, PlanInputs } from "@/lib/plan-address";
import { shortSchool } from "@/lib/plan-model";
import { useSearchOptions } from "@/features/search/useSearchOptions";
import { readLastPlan, rememberLastPlan } from "@/features/plan/useSelections";

export function SearchScreen() {
  const router = useRouter();
  const params = useSearchParams();
  const fromUrl = useMemo(() => parsePlanSearch(params), [params]);
  const [lastPlan, setLastPlan] = useState<PlanInputs | null>(null);
  const search = useSearchOptions(fromUrl);

  useEffect(() => {
    setLastPlan(readLastPlan());
  }, []);

  const limited = limitedGroup(
    search.rows.map(({ universityId, limit }, index) => {
      const school = search.universities.find(({ id }) => id === Number(universityId));
      return {
        name: school ? shortSchool(school.name) : `University ${index + 1}`,
        message: limit?.message ?? "",
        retryAt: limit?.retryAt ?? null,
      };
    }),
  );

  function generate() {
    if (!search.inputs) return;
    rememberLastPlan(search.inputs);
    router.push(planHref(search.inputs));
  }

  return (
    <main className="mx-auto w-full max-w-xl px-6 py-16">
      <p className="text-[11px] tracking-[0.16em] text-neutral-500">{APP_NAME.toUpperCase()}</p>
      <h1 className="mt-3 text-4xl font-medium tracking-tight">Plan your transfer.</h1>
      <p className="mt-3 text-sm leading-6 text-neutral-600">
        Pick your community college and every university you are considering. We combine their articulation
        agreements into one course list.
      </p>
      <div className="mt-4">
        <Notice>No account is needed. Your choices stay in this browser.</Notice>
      </div>

      {lastPlan && (
        <div className="mt-6">
          <Button variant="secondary" className="w-full py-2.5" onClick={() => router.push(planHref(lastPlan))}>
            Continue your last plan
          </Button>
        </div>
      )}

      <Section title="Where you are now" className="mt-10">
        <div className="mt-5 space-y-5">
          <Combobox
            label="ACADEMIC YEAR"
            value={search.yearId}
            placeholder="Select a year"
            options={search.years.map((year) => ({ id: String(year.id), label: year.label }))}
            onChange={search.setYearId}
          />
          <p className="-mt-3 text-xs text-neutral-500">Defaults to the most recent agreements.</p>
          <Combobox
            label="COMMUNITY COLLEGE"
            value={search.collegeId}
            placeholder="Select your college"
            options={search.colleges.map((college) => ({ id: String(college.id), label: college.name }))}
            onChange={search.chooseCollege}
          />
        </div>
      </Section>

      <Section title="Where you want to go" className="mt-5">
        <div className="mt-5 space-y-6">
          {search.rows.map((row, index) => (
            <div key={index} className="space-y-3">
              <div className="flex items-center justify-between">
                <p className="text-[11px] tracking-[0.14em] text-neutral-500">UNIVERSITY {index + 1}</p>
                {search.rows.length > 1 && (
                  <button
                    type="button"
                    className="text-xs text-neutral-500 underline"
                    onClick={() => search.removeUniversity(index)}
                  >
                    Remove
                  </button>
                )}
              </div>
              <Combobox
                label="UNIVERSITY"
                value={row.universityId}
                disabled={!search.collegeId}
                placeholder={search.collegeId ? "Select a university" : "Choose a college first"}
                options={search.universities
                  .filter(
                    (school) =>
                      school.id === Number(row.universityId) || !search.takenUniversities.has(String(school.id)),
                  )
                  .map((school) => ({ id: String(school.id), label: school.name }))}
                onChange={(id) => search.loadMajors(index, id)}
              />
              <Combobox
                label="MAJOR"
                value={row.majorKey}
                disabled={!row.universityId || row.loading}
                placeholder={row.loading ? "Loading majors" : "Select a major"}
                options={row.majors.map((major) => ({ id: major.key, label: major.label }))}
                onChange={(key) => search.chooseMajor(index, key)}
              />
            </div>
          ))}
        </div>
        <div className="mt-6">
          {search.rows.length < search.maxUniversities ? (
            <Button variant="dashed" onClick={search.addUniversity}>
              + Add another university
            </Button>
          ) : (
            <Notice>
              You can compare up to {search.maxUniversities} universities at a time.
              {search.rows.length > search.maxUniversities &&
                ` Remove ${search.rows.length - search.maxUniversities} to continue.`}
            </Notice>
          )}
        </div>
      </Section>

      {limited && (
        <div role="status" className="mt-5">
          <LimitNotice group={limited} />
        </div>
      )}

      {search.error && (
        <div role="alert" className="mt-5">
          <Notice tone="strong">{search.error}</Notice>
        </div>
      )}

      <div className="mt-6">
        <Button className="w-full" disabled={!search.complete} onClick={generate}>
          Generate plan
        </Button>
      </div>
    </main>
  );
}
