# Transferly

Transferly combines ASSIST articulation agreements into one community-college course list. The planner lives in `api/`. The web app lives in `web/`.

The name is a placeholder and is set in one place: `web/src/lib/app.ts`.

## Setup once

```
cd api && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd web && cp .env.example .env.local && cp .env.local .env && npm install
```

Put a long random value in `AUTH_SECRET` in both `web/.env.local` and `web/.env`. Email and password sign-in works without Google keys.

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

The API reuses `api/.cache`, waits 1.5 seconds between ASSIST requests, and backs off on HTTP 429. The cache stays off git.

## Google sign-in

1. In Google Cloud Console, create an OAuth client of type Web application.
2. Add authorized JavaScript origin `http://localhost:3000`.
3. Add authorized redirect URI `http://localhost:3000/api/auth/callback/google`.
4. Put the client id and secret in `web/.env.local` and `web/.env` as `AUTH_GOOGLE_ID` and `AUTH_GOOGLE_SECRET`.
5. Restart `npm run dev`.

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
