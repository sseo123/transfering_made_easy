"""
FastAPI wrapper around the existing ASSIST planner.

The browser talks to the Next.js app; only that app calls this server.
Routes stay here. Every request passes FrontDoor first. Lookups and plan
building live in PlanService. Saved-only is the default, so a cache miss
never contacts assist.org.
"""

import asyncio
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agreement_loader import AgreementLoader
from assist_api import AssistBusy, AssistClient, AssistError
from cache_store import CacheUnavailable, MemoryCacheStore
from front_door import FrontDoor, problem_detail
from plan_service import PlanProblem, PlanService
from settings import MAX_UNIVERSITIES, MINUTE, SAMPLE, api_secret, assist_mode, cache_backend, check_production
from visitor_limits import VisitorLimits

log = logging.getLogger("transferly")
limits = VisitorLimits()


async def forget_old_visitors():
    """Without this, the last visitor of the day would stay in memory all night."""
    while True:
        await asyncio.sleep(MINUTE)
        limits.forget_old()


@asynccontextmanager
async def lifespan(_app):
    check_production()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log.info(
        "Starting: ASSIST %s, %s cache, %s",
        assist_mode(), "memory" if assist_mode() == SAMPLE else cache_backend(),
        "secret set" if api_secret() else "no secret, this machine only",
    )
    sweeper = asyncio.create_task(forget_old_visitors())
    yield
    sweeper.cancel()


app = FastAPI(title="Transferly planner", lifespan=lifespan)
app.middleware("http")(FrontDoor(limits))
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

_client = None
_service = None
_loader = None
_setup_lock = threading.Lock()


def client():
    global _client, _service, _loader
    # The first few requests can arrive together, and two loaders would each keep their own downloads.
    with _setup_lock:
        if _client is None:
            _client = AssistClient()
            _service = PlanService(_client)
            _loader = AgreementLoader(_service, limits)
    return _client


def service():
    client()
    return _service


def loader():
    client()
    return _loader


def fail(status, message, **extra):
    detail, headers = problem_detail(message, **extra)
    raise HTTPException(status_code=status, detail=detail, headers=headers)


def run_service(action):
    try:
        return action()
    except AssistBusy as error:
        fail(503, str(error), retry_after=error.retry_after)
    except AssistError as error:
        log.warning("Could not answer: %s", error)
        fail(502, str(error))
    except PlanProblem as error:
        fail(error.status, error.message, **error.extra)


@app.get("/health")
def health(request: Request):
    """
    Anyone may ask whether the server is alive, which is all a host needs. A
    database outage doesn't fail that, because a restart wouldn't fix it. The
    rest is for callers with the secret.
    """
    if not request.state.trusted:
        return {"ok": True}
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
        "assist_requests": current.pacer.usage(),
    }


@app.get("/limits")
def shown_limits():
    """The limits the search form shows, so the numbers stay in settings.py."""
    return {"max_universities": MAX_UNIVERSITIES}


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
    major_key: str = Field(min_length=1, max_length=200)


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
    """Builds from saved agreements. POST /downloads first for any that aren't."""

    def build():
        service().require_saved(body.college_id, body.year_id, body.targets)
        return service().build(body.college_id, body.year_id, body.targets)

    return run_service(build)


@app.post("/downloads")
def start_downloads(body: PlanIn, request: Request):
    """Start (or retry) whatever these universities still need. Returns at once."""
    return run_service(lambda: loader().start(
        body.college_id, body.year_id, body.targets, request.state.visitor
    ))


@app.get("/downloads")
def downloads(
    request: Request,
    college_id: int = Query(...),
    year_id: int = Query(...),
    to: list[str] = Query(..., min_length=1, description="university_id:major_key, once per university"),
):
    """How each university's download is going. Never starts one."""
    return run_service(lambda: loader().status(
        college_id, year_id, [read_target(value) for value in to], request.state.visitor
    ))
