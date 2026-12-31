"""
FastAPI wrapper around the existing ASSIST planner.

The browser talks to the Next.js app; that app calls this server on localhost.
Routes stay here. Lookups and plan building live in PlanService. Saved-only
is the default, so a cache miss never contacts assist.org.
"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agreement_loader import AgreementLoader
from assist_api import AssistClient, AssistError
from cache_store import CacheUnavailable, MemoryCacheStore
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
_loader = None


def client():
    global _client, _service, _loader
    if _client is None:
        _client = AssistClient()
        _service = PlanService(_client)
        _loader = AgreementLoader(_service)
    return _client


def service():
    client()
    return _service


def loader():
    client()
    return _loader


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
        "cache": "memory" if isinstance(current.cache, MemoryCacheStore) else cache_backend(),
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


def read_target(value):
    """Plan addresses write a target as 79:77/114/to/79/Major/..."""
    university_id, _, major_key = value.partition(":")
    if not university_id.isdecimal() or not major_key:
        raise PlanProblem("Write each university as university_id:major_key.")
    return int(university_id), major_key


class PlanIn(BaseModel):
    college_id: int
    year_id: int
    targets: list[TargetIn] = Field(min_length=1)


@app.post("/plan")
def plan(body: PlanIn):
    return run_service(lambda: service().build(body.college_id, body.year_id, body.targets))


@app.post("/downloads")
def start_downloads(body: PlanIn):
    """Start (or retry) whatever these universities still need. Returns at once."""
    return run_service(lambda: loader().start(body.college_id, body.year_id, body.targets))


@app.get("/downloads")
def downloads(
    college_id: int = Query(...),
    year_id: int = Query(...),
    to: list[str] = Query(..., min_length=1, description="university_id:major_key, once per university"),
):
    """How each university's download is going. Never starts one."""
    return run_service(lambda: loader().status(college_id, year_id, [read_target(value) for value in to]))
