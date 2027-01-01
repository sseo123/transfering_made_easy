-- Shared ASSIST cache. The Python API owns this table.
-- Browsers never read or write it: anon and authenticated get no grants
-- and no row-level policies.

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    CREATE ROLE anon NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    CREATE ROLE authenticated NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
    CREATE ROLE service_role NOLOGIN BYPASSRLS;
  END IF;
END
$$;

CREATE TABLE IF NOT EXISTS public.assist_cache (
  question text PRIMARY KEY,
  digest text NOT NULL UNIQUE,
  answer jsonb NOT NULL,
  saved_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE public.assist_cache IS
  'One saved ASSIST answer per row. Python API only. Closed to browsers.';

CREATE INDEX IF NOT EXISTS assist_cache_saved_at_idx
  ON public.assist_cache (saved_at);

ALTER TABLE public.assist_cache ENABLE ROW LEVEL SECURITY;

-- Supabase grants public tables to anon and authenticated by default.
-- Revoke those grants. Policies alone would not remove a grant.
REVOKE ALL ON TABLE public.assist_cache FROM PUBLIC;
REVOKE ALL ON TABLE public.assist_cache FROM anon;
REVOKE ALL ON TABLE public.assist_cache FROM authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.assist_cache TO service_role;

-- No policies for anon or authenticated. With RLS on and no policy, those
-- roles cannot see or change rows even if a grant is added later.
