# Transferly

Transferly combines ASSIST articulation agreements into one community-college course list. The planner lives in `api/`. The web app lives in `web/`.

The name is a placeholder and is set in one place: `web/src/lib/app.ts`.

## Setup once

```
cd api && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd web && cp .env.example .env.local && cp .env.local .env && npm install
```

Put a long random value in `AUTH_SECRET` in both `web/.env.local` and `web/.env`. Email and password sign-in works without Google keys.

## Start in saved-only mode

Until ASSIST grants permission, the API and the command line tool stay in **saved-only** mode. They read answers already stored in `api/.cache` and never contact assist.org. That is the default: leave `ASSIST_MODE` unset.

This checkout does not include Shawn's full cache. Seed the four saved DVC computing agreements from the test fixtures:

```
cd api && python3 seed_saved_cache.py
```

If you have the cache from Shawn's Mac, copy that folder to `api/.cache` instead. The cache stays off git.

API, from the repo root:

```
cd api && .venv/bin/uvicorn server:app --host 127.0.0.1 --port 8000
```

Check it:

```
curl http://127.0.0.1:8000/health
```

The health response includes `"mode": "saved-only"` and `"cache": "file"` unless the shared Postgres cache is configured. A missing saved answer returns an error and still does not download anything.

The shared cache is optional for local work. See `api/README.md` and `supabase/README.md` for the migration and the import of saved files.

Web, in a second terminal:

```
cd web && npm run dev
```

Open http://localhost:3000. With the seeded cache, plan Diablo Valley College, 2026-2027, and the saved majors: UC Berkeley EECS, UCLA Computer Science, UC San Diego Computer Science, or UC Davis Computer Science & Engineering.

`ASSIST_MODE=sample` serves those same fixtures without writing the cache. Add `ASSIST_SAMPLE_DELAY=2` to slow each answer down and see the loading screen. `ASSIST_MODE=live` turns downloads on. Use live mode only after ASSIST agrees. Live requests still wait 1.5 seconds apart, including when several students ask at once.

## Google sign-in

1. In Google Cloud Console, create an OAuth client of type Web application.
2. Add authorized JavaScript origin `http://localhost:3000`.
3. Add authorized redirect URI `http://localhost:3000/api/auth/callback/google`.
4. Put the client id and secret in `web/.env.local` and `web/.env` as `AUTH_GOOGLE_ID` and `AUTH_GOOGLE_SECRET`.
5. Restart `npm run dev`.

## Planner CLI

The original command-line planner still runs from `api/`:

```
cd api && python3 seed_saved_cache.py
python3 transfer_plan.py --from DVC --to "UC Berkeley" EECS
python3 -m unittest discover -s tests
```

The CLI is saved-only by default, same as the API. `--offline` still forces saved-only. `--refresh` works only when `ASSIST_MODE=live`.

## Limits

- Only schools on ASSIST. Stanford is not available.
- Major agreements only, not GE / IGETC / Cal-GETC.
- A few ASSIST instructions stay marked for review.
- Each university uses its own newest year that has an agreement.
- Semester and quarter units are not converted.
