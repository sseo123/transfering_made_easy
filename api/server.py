"""
FastAPI wrapper around the existing ASSIST planner.

The browser talks to the Next.js app; that app calls this server on localhost.
Routes stay here. Lookups and plan building live in PlanService. Saved-only
is the default, so a cache miss never contacts assist.org.
"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from assist_api import AssistClient, AssistError
from cache_store import CacheUnavailable
from plan_service import PlanProblem, PlanService
from settings import assist_mode, cache_backend

app = FastAPI(title="Transferly planner")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

_client = None
_service = None


def client():
    global _client, _service
    if _client is None:
        _client = AssistClient()
        _service = PlanService(_client)
    return _client


def service():
    client()
    return _service


def fail(status, message, **extra):
    raise HTTPException(status_code=status, detail={"message": message, **extra})


def run_service(action):
    try:
        return action()
    except AssistError as error:
        fail(502, str(error))
    except PlanProblem as error:
        fail(error.status, error.message, **error.extra)


@app.get("/health")
def health():
    current = client()
    cache_ok = True
    try:
        current.cache.ping()
    except CacheUnavailable:
        cache_ok = False
    return {
        "ok": cache_ok,
        "mode": "saved-only" if current.offline else current.mode,
        "cache": cache_backend(),
        "assist_mode": assist_mode(),
    }


@app.get("/years")
def years():
    return run_service(lambda: service().years())


@app.get("/colleges")
def colleges():
    return run_service(lambda: service().colleges())


@app.get("/universities")
def universities(college_id: int = Query(...), year_id: int = Query(...)):
    """Universities that have an agreement with this college in the chosen year."""
    return run_service(lambda: service().universities(college_id, year_id))


@app.get("/majors")
def majors(
    college_id: int = Query(...),
    university_id: int = Query(...),
    year_id: int = Query(...),
):
    return run_service(lambda: service().majors(college_id, university_id, year_id))


class TargetIn(BaseModel):
    university_id: int
    major_key: str = Field(min_length=1)


class PlanIn(BaseModel):
    college_id: int
    year_id: int
    targets: list[TargetIn] = Field(min_length=1)


@app.post("/plan")
def plan(body: PlanIn):
    return run_service(lambda: service().build(body.college_id, body.year_id, body.targets))
