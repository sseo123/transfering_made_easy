"use client";

import { useEffect, useMemo, useState } from "react";
import { plannerGet, startDownloads } from "@/lib/api";
import { PlanInputs } from "@/lib/plan-address";

export type Year = { id: number; label: string };
export type School = { id: number; name: string };
export type Major = { key: string; label: string };
export type SearchRow = { universityId: string; majorKey: string; majors: Major[]; loading: boolean };

const EMPTY_ROW: SearchRow = { universityId: "", majorKey: "", majors: [], loading: false };

export function useSearchOptions(initial?: PlanInputs | null) {
  const [years, setYears] = useState<Year[]>([]);
  const [yearId, setYearId] = useState(initial ? String(initial.year_id) : "");
  const [colleges, setColleges] = useState<School[]>([]);
  const [collegeId, setCollegeId] = useState(initial ? String(initial.college_id) : "");
  const [universities, setUniversities] = useState<School[]>([]);
  const [rows, setRows] = useState<SearchRow[]>(
    initial?.targets.length
      ? initial.targets.map((target) => ({
          universityId: String(target.university_id),
          majorKey: target.major_key,
          majors: [],
          loading: true,
        }))
      : [{ ...EMPTY_ROW }],
  );
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([plannerGet("years"), plannerGet("colleges")])
      .then(([yearData, collegeData]) => {
        setYears(yearData.years || []);
        setYearId((current) => current || String(yearData.default_year_id || yearData.years?.[0]?.id || ""));
        setColleges(collegeData.colleges || []);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!collegeId || !yearId) {
      setUniversities([]);
      return;
    }
    plannerGet(`universities?college_id=${collegeId}&year_id=${yearId}`)
      .then((data) => setUniversities(data.universities || []))
      .catch((err: Error) => setError(err.message));
  }, [collegeId, yearId]);

  useEffect(() => {
    if (!collegeId || !yearId) return;
    rows.forEach((row, index) => {
      if (!row.universityId || row.majors.length || !row.loading) return;
      plannerGet(`majors?college_id=${collegeId}&university_id=${row.universityId}&year_id=${yearId}`)
        .then((data) => {
          setRows((current) =>
            current.map((item, rowIndex) =>
              rowIndex === index ? { ...item, majors: data.majors || [], loading: false } : item,
            ),
          );
        })
        .catch((err: Error) => {
          setError(err.message);
          setRows((current) =>
            current.map((item, rowIndex) => (rowIndex === index ? { ...item, loading: false } : item)),
          );
        });
    });
  }, [collegeId, yearId, rows]);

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
      const data = await plannerGet(
        `majors?college_id=${collegeId}&university_id=${universityId}&year_id=${yearId}`,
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

  function chooseCollege(id: string) {
    setCollegeId(id);
    setRows([{ ...EMPTY_ROW }]);
  }

  function addUniversity() {
    setRows((current) => [...current, { ...EMPTY_ROW }]);
  }

  function removeUniversity(index: number) {
    setRows((current) => current.filter((_, rowIndex) => rowIndex !== index));
  }

  function chooseMajor(index: number, majorKey: string) {
    setRows((current) => current.map((item, rowIndex) => (rowIndex === index ? { ...item, majorKey } : item)));
    // A head start while the student fills in the rest. The plan page asks again and shows any problem.
    startDownloads({
      college_id: Number(collegeId),
      year_id: Number(yearId),
      targets: [{ university_id: Number(rows[index].universityId), major_key: majorKey }],
    }).catch(() => {});
  }

  const inputs: PlanInputs | null = complete
    ? {
        college_id: Number(collegeId),
        year_id: Number(yearId),
        targets: rows.map((row) => ({ university_id: Number(row.universityId), major_key: row.majorKey })),
      }
    : null;

  return {
    years,
    yearId,
    setYearId,
    colleges,
    collegeId,
    chooseCollege,
    universities,
    rows,
    takenUniversities,
    error,
    setError,
    complete,
    loadMajors,
    addUniversity,
    removeUniversity,
    chooseMajor,
    inputs,
  };
}
