"""
FastAPI wrapper around the existing ASSIST planner.

The browser talks to the Next.js app; that app calls this server on localhost.
Every ASSIST answer still goes through AssistClient, so the .cache folder,
the 1.5 second pause, and the 429 backoff stay exactly as they are.
"""

from datetime import date

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agreement_parser import parse_agreement
from assist_api import AssistClient, AssistError, current_name
from merger import build_plan
from transfer_plan import Problem, majors_for, year_label

app = FastAPI(title="Transferly planner")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

_client = AssistClient()


def client():
    return _client


def fail(status, message, **extra):
    raise HTTPException(status_code=status, detail={"message": message, **extra})


def institution_or_404(institution_id, community_college):
    for item in client().institutions():
        if item.get("id") == institution_id and bool(item.get("isCommunityCollege")) == community_college:
            return item
    kind = "community college" if community_college else "university"
    fail(404, f"No {kind} with id {institution_id}.")


def school_payload(institution):
    return {
        "id": institution["id"],
        "name": current_name(institution),
        "code": (institution.get("code") or "").strip(),
    }


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/years")
def years():
    try:
        rows = client().academic_years()
    except AssistError as error:
        fail(502, str(error))
    ordered = sorted(rows, key=lambda row: row.get("fallYear") or 0, reverse=True)
    # ASSIST lists upcoming years before agreements exist. Default to the
    # academic year now in progress (fall starts in August).
    today = date.today()
    current_fall = today.year if today.month >= 8 else today.year - 1
    default = next((row for row in ordered if row.get("fallYear") == current_fall), ordered[0] if ordered else None)
    return {
        "default_year_id": default["id"] if default else None,
        "years": [
            {
                "id": row["id"],
                "fallYear": row["fallYear"],
                "label": f"{row['fallYear']}-{row['fallYear'] + 1}",
            }
            for row in ordered
        ],
    }


@app.get("/colleges")
def colleges():
    try:
        institutions = client().institutions()
    except AssistError as error:
        fail(502, str(error))
    rows = [school_payload(item) for item in institutions if item.get("isCommunityCollege")]
    rows.sort(key=lambda row: row["name"].lower())
    return {"colleges": rows}


@app.get("/universities")
def universities(college_id: int = Query(...), year_id: int = Query(...)):
    """Universities that have an agreement with this college in the chosen year."""
    try:
        institutions = client().institutions()
        college = institution_or_404(college_id, True)
        partner_years = client().partner_years(college["id"])
    except AssistError as error:
        fail(502, str(error))
    by_id = {item["id"]: item for item in institutions}
    rows = []
    for university_id, year_ids in partner_years.items():
        if year_id not in year_ids:
            continue
        institution = by_id.get(university_id)
        if not institution or institution.get("isCommunityCollege"):
            continue
        rows.append(school_payload(institution))
    rows.sort(key=lambda row: row["name"].lower())
    return {"universities": rows, "college": school_payload(college)}


@app.get("/majors")
def majors(
    college_id: int = Query(...),
    university_id: int = Query(...),
    year_id: int = Query(...),
):
    try:
        college = institution_or_404(college_id, True)
        university = institution_or_404(university_id, False)
        years_by_id = {year["id"]: year["fallYear"] for year in client().academic_years()}
        partner_years = client().partner_years(college["id"])
        used_year, found = majors_for(
            client(), college, university, years_by_id.get(year_id), years_by_id, partner_years
        )
    except AssistError as error:
        fail(502, str(error))
    except Exception as error:
        # transfer_plan.Problem is a plain Exception subclass named Problem.
        if isinstance(error, Problem):
            fail(404, str(error))
        raise
    labels = sorted(found, key=lambda major: major["label"].lower())
    return {
        "year_id": used_year,
        "year": year_label(years_by_id, used_year),
        "majors": [{"key": major["key"], "label": major["label"]} for major in labels],
    }


class TargetIn(BaseModel):
    university_id: int
    major_key: str = Field(min_length=1)


class PlanIn(BaseModel):
    college_id: int
    year_id: int
    targets: list[TargetIn] = Field(min_length=1)


@app.post("/plan")
def plan(body: PlanIn):
    if len({target.university_id for target in body.targets}) != len(body.targets):
        fail(400, "Each university can be chosen only once.")
    try:
        college = institution_or_404(body.college_id, True)
        years_by_id = {year["id"]: year["fallYear"] for year in client().academic_years()}
        partner_years = client().partner_years(college["id"])
        agreements = []
        for target in body.targets:
            university = institution_or_404(target.university_id, False)
            used_year, found = majors_for(
                client(),
                college,
                university,
                years_by_id.get(body.year_id),
                years_by_id,
                partner_years,
            )
            match = next((major for major in found if major.get("key") == target.major_key), None)
            if match is None:
                fail(
                    400,
                    f"That major is not on the {year_label(years_by_id, used_year)} agreement "
                    f"between {current_name(college)} and {current_name(university)}.",
                    majors=[{"key": major["key"], "label": major["label"]} for major in found],
                )
            agreements.append(parse_agreement(client().get_agreement(match["key"]), match["key"]))
    except AssistError as error:
        fail(502, str(error))
    except HTTPException:
        raise
    except Exception as error:
        if isinstance(error, Problem):
            fail(404, str(error))
        raise

    data = build_plan(agreements).to_dict()
    data["college_id"] = college["id"]
    data["year_id"] = body.year_id
    data["requested_year"] = year_label(years_by_id, body.year_id)
    return data
