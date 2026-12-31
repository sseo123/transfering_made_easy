# Transferly

Transferly combines ASSIST articulation agreements into one community-college course list. The planner lives in `api/`. The web app lives in `web/`.

The name is a placeholder and is set in one place: `web/src/lib/app.ts`.

## Setup once

```
cd api && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd web && cp .env.example .env.local && npm install
```

## Start

API, from the repo root:

```
cd api && .venv/bin/uvicorn server:app --host 127.0.0.1 --port 8000
```

Web, in a second terminal:

```
cd web && npm run dev
```

Open http://localhost:3000.

No account is needed. Search goes straight to the plan at its own address. Choices stay in the browser.

The API reuses `api/.cache`, waits 1.5 seconds between ASSIST requests, and backs off on HTTP 429. The cache stays off git.

## Planner CLI

The original command-line planner still runs from `api/`:

```
cd api && python3 transfer_plan.py --from DVC --to "UC Berkeley" EECS
python3 -m unittest discover -s tests
```

## Limits

- Only schools on ASSIST. Stanford is not available.
- Major agreements only, not GE / IGETC / Cal-GETC.
- A few ASSIST instructions stay marked for review.
- Each university uses its own newest year that has an agreement.
- Semester and quarter units are not converted.
