"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useSession } from "next-auth/react";
import { APP_NAME } from "@/lib/app";
import { Combobox } from "@/components/Combobox";

type Year = { id: number; label: string };
type School = { id: number; name: string };
type Major = { key: string; label: string };
type Row = { universityId: string; majorKey: string; majors: Major[]; loading: boolean };

const PENDING = "transferly.pending";

async function readJson(url: string, init?: RequestInit) {
  const response = await fetch(url, init);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.message || "Request failed.");
  return body;
}

export function SearchScreen() {
  const router = useRouter();
  const { data: session } = useSession();
  const [years, setYears] = useState<Year[]>([]);
  const [yearId, setYearId] = useState("");
  const [colleges, setColleges] = useState<School[]>([]);
  const [collegeId, setCollegeId] = useState("");
  const [universities, setUniversities] = useState<School[]>([]);
  const [rows, setRows] = useState<Row[]>([{ universityId: "", majorKey: "", majors: [], loading: false }]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    Promise.all([readJson("/api/planner/years"), readJson("/api/planner/colleges")])
      .then(([yearData, collegeData]) => {
        setYears(yearData.years || []);
        setYearId(String(yearData.default_year_id || yearData.years?.[0]?.id || ""));
        setColleges(collegeData.colleges || []);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!collegeId || !yearId) {
      setUniversities([]);
      return;
    }
    readJson(`/api/planner/universities?college_id=${collegeId}&year_id=${yearId}`)
      .then((data) => setUniversities(data.universities || []))
      .catch((err: Error) => setError(err.message));
  }, [collegeId, yearId]);

  const complete =
    Boolean(collegeId && yearId) && rows.every((row) => row.universityId && row.majorKey) && rows.length > 0;

  const takenUniversities = useMemo(() => new Set(rows.map((row) => row.universityId).filter(Boolean)), [rows]);

  async function loadMajors(index: number, universityId: string) {
    setRows((current) =>
      current.map((row, rowIndex) =>
        rowIndex === index ? { ...row, universityId, majorKey: "", majors: [], loading: true } : row,
      ),
    );
    try {
      const data = await readJson(
        `/api/planner/majors?college_id=${collegeId}&university_id=${universityId}&year_id=${yearId}`,
      );
      setRows((current) =>
        current.map((row, rowIndex) =>
          rowIndex === index ? { ...row, majors: data.majors || [], loading: false } : row,
        ),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load majors.");
      setRows((current) =>
        current.map((row, rowIndex) => (rowIndex === index ? { ...row, loading: false } : row)),
      );
    }
  }

  async function generate() {
    setBusy(true);
    setError("");
    try {
      const inputs = {
        college_id: Number(collegeId),
        year_id: Number(yearId),
        targets: rows.map((row) => ({ university_id: Number(row.universityId), major_key: row.majorKey })),
      };
      const plan = await readJson("/api/planner/plan", { method: "POST", body: JSON.stringify(inputs) });
      const pending = { inputs, plan };
      sessionStorage.setItem(PENDING, JSON.stringify(pending));
      if (session?.user) {
        const saved = await readJson("/api/plans", { method: "POST", body: JSON.stringify(pending) });
        router.push(`/plans/${saved.id}`);
        return;
      }
      router.push("/signup");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate the plan.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto w-full max-w-xl px-6 py-16">
      <p className="text-[11px] tracking-[0.16em] text-neutral-500">{APP_NAME.toUpperCase()}</p>
      <h1 className="mt-3 text-4xl font-medium tracking-tight">Plan your transfer.</h1>
      <p className="mt-3 text-sm leading-6 text-neutral-600">
        Pick your community college and every university you are considering. We combine their articulation
        agreements into one course list.
      </p>

      <section className="mt-10 border border-neutral-200 p-5">
        <h2 className="text-sm font-medium">Where you are now</h2>
        <div className="mt-5 space-y-5">
          <Combobox
            label="ACADEMIC YEAR"
            value={yearId}
            placeholder="Select a year"
            options={years.map((year) => ({ id: String(year.id), label: year.label }))}
            onChange={setYearId}
          />
          <p className="-mt-3 text-xs text-neutral-500">Defaults to the most recent agreements.</p>
          <Combobox
            label="COMMUNITY COLLEGE"
            value={collegeId}
            placeholder="Select your college"
            options={colleges.map((college) => ({ id: String(college.id), label: college.name }))}
            onChange={(id) => {
              setCollegeId(id);
              setRows([{ universityId: "", majorKey: "", majors: [], loading: false }]);
            }}
          />
        </div>
      </section>

      <section className="mt-5 border border-neutral-200 p-5">
        <h2 className="text-sm font-medium">Where you want to go</h2>
        <div className="mt-5 space-y-6">
          {rows.map((row, index) => (
            <div key={index} className="space-y-3">
              <div className="flex items-center justify-between">
                <p className="text-[11px] tracking-[0.14em] text-neutral-500">UNIVERSITY {index + 1}</p>
                {rows.length > 1 && (
                  <button
                    type="button"
                    className="text-xs text-neutral-500 underline"
                    onClick={() => setRows((current) => current.filter((_, rowIndex) => rowIndex !== index))}
                  >
                    Remove
                  </button>
                )}
              </div>
              <Combobox
                label="UNIVERSITY"
                value={row.universityId}
                disabled={!collegeId}
                placeholder={collegeId ? "Select a university" : "Choose a college first"}
                options={universities
                  .filter((school) => school.id === Number(row.universityId) || !takenUniversities.has(String(school.id)))
                  .map((school) => ({ id: String(school.id), label: school.name }))}
                onChange={(id) => loadMajors(index, id)}
              />
              <Combobox
                label="MAJOR"
                value={row.majorKey}
                disabled={!row.universityId || row.loading}
                placeholder={row.loading ? "Loading majors" : "Select a major"}
                options={row.majors.map((major) => ({ id: major.key, label: major.label }))}
                onChange={(key) =>
                  setRows((current) =>
                    current.map((item, rowIndex) => (rowIndex === index ? { ...item, majorKey: key } : item)),
                  )
                }
              />
            </div>
          ))}
        </div>
        <button
          type="button"
          className="mt-6 w-full border border-dashed border-neutral-300 px-3 py-2.5 text-sm"
          onClick={() => setRows((current) => [...current, { universityId: "", majorKey: "", majors: [], loading: false }])}
        >
          + Add another university
        </button>
      </section>

      {error && <p className="mt-4 text-sm text-neutral-800">{error}</p>}

      <button
        type="button"
        disabled={!complete || busy}
        onClick={generate}
        className="mt-6 w-full bg-black px-4 py-3 text-sm text-white disabled:bg-neutral-300"
      >
        {busy ? "Generating plan…" : "Generate plan"}
      </button>
    </main>
  );
}
