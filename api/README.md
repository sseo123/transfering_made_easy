# ASSIST transfer planner

ASSIST (assist.org) shows one university at a time. If you are aiming for
UC Berkeley, UCLA and UC San Diego, etc, you need multiple tabs and a lot of
cross-checking.

This tool takes your community college plus a list of universities and majors,
downloads those agreements from ASSIST, and prints **one combined list** of
the community college courses to take, with a tag on each course showing which
universities it counts for.

The command line tool needs Python 3. The web API also needs the packages
in `requirements.txt`. The shared Postgres cache needs those packages too.
Local work can keep using the file cache in `.cache` with no database.

## Saved-only mode (the default)

Until ASSIST grants permission, this tool never contacts assist.org. It
reads answers already saved in `.cache`. Leave `ASSIST_MODE` unset, or set
`ASSIST_MODE=saved-only`.

If `.cache` is empty, seed the four DVC computing agreements that ship with
the tests:

```
python3 seed_saved_cache.py
```

If you already have a `.cache` folder from an earlier download, copy it
here instead. Then run the planner as usual. A question with no saved
answer stops with an error; it does not download.

`ASSIST_MODE=sample` serves the test fixtures directly and keeps them only in
memory. They count against the limits below just like real downloads. Add `ASSIST_SAMPLE_DELAY=2` to make each answer take 2 seconds, which
is how to see the website's loading screen. `ASSIST_MODE=live` turns downloads back on, and only after ASSIST agrees.

## Quick start

Open a terminal in this folder and run:

```
python3 seed_saved_cache.py
python3 transfer_plan.py
```

It asks for your community college, then for each university and major. Press
Enter on an empty line when you have added them all.

Or put everything on one line. Each `--to` takes a university and a major:

```
python3 transfer_plan.py --from "Diablo Valley College" \
    --to "UC Berkeley" "EECS" \
    --to "UCLA" "Computer Science" \
    --to "UC San Diego" "Computer Science"
```

You do not have to type official names. `DVC`, `diablo valley`, `UCB`,
`berkeley`, `UC Berkeley` and `EECS` all work. If what you type could mean
several things (for example `san diego`), the tool lists the candidates and
asks; it never quietly picks one.

Not sure what a major is called? List them:

```
python3 transfer_plan.py --from DVC --majors "UCLA"
```

## Reading the output

Each numbered **card** is one thing to take at your college. The `[TAGS]` on
the right are the universities it counts for. Under the card, one line per
university says what that university calls the requirement.

**One course, several universities**

```
  1. MATH 192  Analytic Geometry and Calculus I (5 units)       [UCB] [UCLA] [UCSD]
       UCB   MATH 51
       UCLA  MATH 31A
       UCSD  MATH 20A
```

**An AND** (one university wants two courses together for one requirement)

```
  4. MATH 194 AND MATH 294  (take both)                                       [UCB]
       MATH 194     Linear Algebra (3 units)
       MATH 294     Differential Equations (5 units)
       UCB   MATH 54
       -> MATH 194 is also on card 12 (UCLA, UCSD)
       -> MATH 294 is also on card 13 (UCLA)
```

**An OR** (any one of the options satisfies every university tagged)

```
  7. CHOOSE 1 of these 3 options                                       [UCB] [UCLA]
       o ENGL 122AL   Academic Reading and Writing for Multilingual Students (5 units)
       o ENGL C1000   Academic Reading and Writing (3 units)
       o ENGL C1000E  Academic Reading and Writing (5 units)
       (any one of these counts for all of: UCB, UCLA)
       UCB   Courses that satisfy Reading & Composition A
       UCLA  ENGCOMP 3
```

**A "complete 1 from the following" list from one university** is shown the
way ASSIST shows it (university course on the left, your college's course on
the right):

```
  9. CHOOSE: Complete 1 course from the following                             [UCB]
         BIOLOGY 1A AND BIOLOGY 1AL  <-  BIOL 130
         CHEM 1A AND CHEM 1AL        <-  CHEM 120
         PHYSICS 7C                  <-  PHYS 231
         ...
       tip: PHYS 231 is already on your list: card 15 (UCLA)
```

Small print you may see under a card:

| Text | Meaning |
| --- | --- |
| `(only recommended by UCB)` | The card is required because another university requires it; this one only recommends it. |
| `UCSD alone would also accept: ...` | Other options that university takes, which do not work for the others on the card. |
| `note: ...` | ASSIST's own small print for that course. |
| `-> also part of card 15` | The same course appears in another card. |
| `tip: X is already on your list` | One of the options is a course you are taking anyway. |

The output has these parts, in order:

1. **Your targets** – the universities and majors, with their tags.
2. **REQUIRED** – at least one of your universities requires it.
3. **RECOMMENDED** – nobody requires it, but someone recommends it
   (ASSIST wording such as "strongly recommended").
4. **NOT OFFERED AT (your college)** – on a university's list, but ASSIST
   shows no matching course at your college.
5. **CHECK THESE YOURSELF ON ASSIST** – instructions the tool refuses to
   interpret (see "What it will not do" below). Shown exactly as ASSIST lists
   them.
6. Links to the official agreements, and a summary.

## The rules it follows

These are the decisions the tool was built around:

1. **Same course at several universities becomes one card**, tagged with all
   of them.
2. **Partial overlap keeps what works for everyone.** If Berkeley accepts
   "A or B" and UCSD accepts only "A", the card says "A", since that one
   course covers both. Berkeley's full list is still shown as
   "UCB alone would also accept: B".
3. **Nothing in common stays separate.** If no single option satisfies both
   universities, they get separate cards.
4. **AND stays AND.** If Berkeley needs two courses together while UCLA needs
   each on its own, Berkeley's pair is its own card, tagged `[UCB]`, and it
   points at the single-course cards.
5. **Required beats recommended.** If one university requires a course and
   another only recommends it, the card goes under REQUIRED and says who only
   recommends it.
6. **Within one university, requirements share a card only when they accept
   exactly the same courses** (UCLA's MATH 32A and MATH 32B are both DVC
   MATH 292). Two different pick-from-a-list requirements at the same
   university stay separate; the tool does not assume one course can count
   for both, and says so when it spots the possibility.

## Options

| Option | What it does |
| --- | --- |
| `--from COLLEGE` | Your community college. |
| `--to UNIVERSITY MAJOR` | A target. Repeat for each one. |
| `--details` | Show every university's full list and ASSIST's headings under each card. |
| `--json plan.json` | Also save the plan as a data file (this is what a web app would read). |
| `--majors UNIVERSITY` | List the majors ASSIST has for that university, then stop. |
| `--year 2025` | Use the 2025-2026 agreements instead of the newest. |
| `--offline` | Do not contact ASSIST; use only data saved by earlier runs. |
| `--refresh` | Ignore saved data and download again. Needs `ASSIST_MODE=live`. |
| `--no-color` | Plain text without colours. |
| `--verbose` | Show each request made to assist.org. |

## What it will not do

Read this before relying on the output.

- **It is a planning aid, not advice.** Confirm with a counselor and with the
  official agreement (linked at the bottom of the output) before choosing
  classes.
- **It only reads the major agreement.** General education, IGETC/Cal-GETC,
  GPA minimums, and the "general information" text at the top of an ASSIST
  agreement are not included.
- **It does not guess at instructions it cannot count.** Examples:
  "Complete 8 units from the following", "Complete 1 sequence from the
  following" (ASSIST does not say which rows form a sequence), "up to 2
  courses". These go under CHECK THESE YOURSELF and are left out of the cards
  and the summary. Across the 69 agreements used for testing, 19 of 653
  requirements ended up there.
- **Required vs recommended is read from ASSIST's wording.** A requirement is
  "recommended" only when its label, section, group or heading says so
  ("recommended", "not required"). Everything else counts as required, because
  wrongly calling a required course optional is the worse mistake. For
  example UCLA's "ADDITIONAL MAJOR PREPARATION COURSES" is treated as
  required.
- **Each university uses its own newest year.** If one university has
  published 2026-2027 and another has not, the plan mixes years; the year is
  printed next to each target.
- **The merge is simple on purpose.** It finds a course that satisfies
  several universities at once; it does not search for the plan with the
  fewest total units.

## Being polite to ASSIST

Saved-only mode is the default, so a normal run does not contact ASSIST at
all. When live downloads are turned on, the tool reads the same public data
the assist.org page loads, without logging in. It waits 1.5 seconds between
requests, including when several requests start together, and saves every
answer in the `.cache` folder for 7 days.

ASSIST limits how fast you can ask: during development it answered "too many
requests" after roughly 50 requests in a row. If that happens the tool waits
and retries twice, then stops with a message. To stay under that, everything
in one process shares a cap of 40 requests per 15 minutes, and past it the tool
stops and says so. Check ASSIST's terms of use
before using this for anything beyond personal planning.

## The files

| File | What it does |
| --- | --- |
| `transfer_plan.py` | The program you run. Runs the four steps below in order. |
| `assist_api.py` | Step 1. `AssistClient` combines the source, cache, and pacer. |
| `assist_source.py` | Fetch one ASSIST answer: website, saved-only, sample fixtures, official API later. |
| `cache_store.py` | Save and load answers. Files locally; Supabase online. |
| `supabase_cache.py` | Postgres `CacheStore`. The API is the only reader and writer. |
| `apply_cache_migration.py` | Create the cache table, grants, and row level security. |
| `import_file_cache.py` | Copy a `.cache` folder into the shared table. |
| `request_pacer.py` | Space out live ASSIST requests, including simultaneous ones, and cap them for the whole site. |
| `visitor_limits.py` | Decide whether a visitor may start a download. |
| `sliding_window.py` | Count how often something happened lately. Used by the two above. |
| `front_door.py` | Check the shared secret and the general limit before any route. |
| `plan_service.py` | Check a request and build the plan. Used by the API and the CLI. |
| `agreement_loader.py` | Download agreements in the background, and report how each one is going. |
| `settings.py` | `ASSIST_MODE`: saved-only (default), sample, or live. Every limit, and the shared secret. |
| `seed_saved_cache.py` | Copy the test fixtures into `.cache` for local saved-only runs. |
| `server.py` | HTTP routes only. |
| `agreement_parser.py` | Step 2. Turns one agreement into plain requirements ("MATH 54 needs MATH 194 AND MATH 294"). |
| `merger.py` | Step 3. Combines the universities into cards using the rules above. |
| `display.py` | Step 4. Prints the cards. |
| `finder.py` | Matches what you type ("UCB", "EECS") to ASSIST's official names. |
| `course_codes.py` | Writes a course code one way, so "MATH-193" and "MATH 193" match. |
| `prerequisite_source.py` | Where prerequisite rules will plug in. Knows none yet. |
| `tests/` | Automatic checks, including saved copies of four real agreements. |
| `.cache/` | Saved answers from ASSIST. Safe to delete. |
| `UCD_agreement.json`, `explore.py` | The original experiments (see below). |

Every file starts with a plain-English explanation of what it does.

### For the web app

`--json plan.json` writes everything the terminal view shows, as data:

- `targets` – tag, school, major, year, link.
- `cards` – each with `number`, `level` (`required`/`recommended`), `kind`
  (`course`, `and`, `choice`), `options` (what to take; each option is a list
  of courses that go together), `tags`, `members` (each university's own
  requirement with its full option list and ASSIST rows), `overlaps`,
  `covered`. Each member has an `id` that stays the same between downloads,
  so choices can be saved against it (card `number`s change when a university
  is added).
- `unavailable`, `review` – the two side lists.
- `courses` – title, units and subject for every community college course
  mentioned.
- `summary` – the headline numbers.

### Downloads in the background

A new agreement can take a while, so the website starts the downloads first
and asks for the plan once they are done:

| Route | What it does |
| --- | --- |
| `POST /downloads` | Same body as `POST /plan`. Starts what isn't saved yet, retries what failed, and returns at once. |
| `GET /downloads?college_id=..&year_id=..&to=79:KEY&to=117:KEY` | How each university is going. Never starts a download. |

Both answer with one entry per university. `state` is `not-started`,
`waiting`, `downloading`, `ready` or `failed`. A failed entry has a `message`
for the student, and `can_retry` says whether trying again could help. At a
limit, `retry_after` is the seconds until it will.
Progress lives in memory, so after a restart unfinished downloads read
`not-started` and need another `POST`. `POST /plan` never downloads an
agreement: it answers 409 if one isn't saved yet.

A web app can also skip the terminal entirely and call the Python functions:

```python
from assist_api import AssistClient
from plan_service import PlanService

client = AssistClient()  # saved-only unless ASSIST_MODE=live
plan = PlanService(client).build_from_keys(
    ["77/114/to/79/Major/3c5d668a-ee5e-43b8-3f71-08dec89fcc4a"]  # from client.list_majors(...)
)
data = plan.to_dict()
```

## Checking that it works

```
python3 -m unittest discover -s tests
```

This runs every check without touching the internet. They cover each merge rule
on a small made-up example, and the real DVC agreements for UC Berkeley EECS,
UCLA Computer Science, UC San Diego Computer Science and UC Davis Computer
Science & Engineering, compared by hand against assist.org.

Postgres tests run when a local database is reachable at
`CACHE_DATABASE_URL` (default
`postgresql://transferly:transferly@127.0.0.1:5432/transferly_cache_test`).
They skip if that database is down.

## Shared cache (Supabase)

Leave `CACHE_BACKEND` unset for the local file cache. After a Supabase
project exists:

1. Copy the database URI. Never put it in the website or in git.
2. `CACHE_DATABASE_URL='postgresql://...' python3 apply_cache_migration.py`
3. `CACHE_DATABASE_URL='postgresql://...' python3 import_file_cache.py --from .cache`
4. On the API host set `CACHE_BACKEND=supabase` and `CACHE_DATABASE_URL`.
   Leave `ASSIST_MODE` unset until ASSIST agrees.

The table has row level security on, and `anon` and `authenticated` have
no grants and no policies. Browsers cannot read or write it.

## Putting the API online

| Setting | Needed | What it is |
| --- | --- | --- |
| `API_SHARED_SECRET` | Yes | A random value of at least 32 characters, such as `openssl rand -hex 32` prints. The website needs the same one. Never put it in git. |
| `APP_ENV=production` | Except on Render, which is recognized by itself | Makes the server refuse to start without that secret. |
| `CACHE_BACKEND`, `CACHE_DATABASE_URL` | For the shared cache | See above. |
| `ASSIST_MODE` | Not until ASSIST agrees | `live` turns downloads on. |

Start it as **one process on one instance**, because the limits live in its memory:

```
uvicorn server:app --host 0.0.0.0 --port $PORT --workers 1
```

Say `--workers 1` even though it is the default: Render sets
`WEB_CONCURRENCY`, which uvicorn otherwise follows. During a deploy the old
and new instance can overlap for a moment, each with its own counts.

With no secret, for local work, the server answers only the machine it runs on.

### Health and logs

`GET /health` needs no secret and answers `{"ok": true}` while the server is
running, so use it as the host's health check. With the secret in an
`X-Transferly-Secret` header it also reports the mode, whether the cache can be
reached, and how much of the ASSIST allowance is used. Look in the logs for
`429` (ASSIST refusing), `Whole-site limit`, `cache is unavailable`, and
`secret` (a request without the right one). Logs never contain a visitor's
cookie or address.

### Limits

All the numbers are in `settings.py`.

- **Universities per plan:** 5.
- **New agreements:** 10 an hour for each visitor and 40 for each network. Only
  a download this visitor starts counts. A saved agreement, one that is already
  on its way, and one stopped by the whole-site cap don't. One that ASSIST
  fails to send does, since ASSIST was asked.
- **Requests to ASSIST, whole site:** 40 per 15 minutes, lists and retries
  included.
- **General traffic:** 300 requests a minute for each visitor and 3,000 for
  each network.

A visitor is a random cookie plus a network address, both passed on by the
website in headers that count only alongside the secret. `X-Forwarded-For` is
never read. Both are kept only in memory, scrambled with a key that changes at
every start, and dropped about a minute after their limit's time is up, so
within 61 minutes.

## Where the data comes from

The first experiment in this folder:

> UCD_agreement.json -> got this by inspecting website and then going to
> agreements in the network tab

The tool does the same thing automatically. The assist.org page loads its
data from a few addresses under `https://assist.org/api/`:

| Address | Gives |
| --- | --- |
| `institutions` | Every school and its id number. |
| `AcademicYears` | Year id numbers (77 = 2026-2027). |
| `institutions/{college id}/agreements` | Which years exist for each university. |
| `agreements?receivingInstitutionId=..&sendingInstitutionId=..&academicYearId=..&categoryCode=major` | The list of majors, each with a key. |
| `articulation/Agreements?Key=...` | One full agreement (what `UCD_agreement.json` is). |

ASSIST only answers if the request carries a visitor token that its home page
hands out, so the website source visits the home page first. Saved-only mode
never makes that visit.
