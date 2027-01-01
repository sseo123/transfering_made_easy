# Shared ASSIST cache

The Python API owns `public.assist_cache`. The website and browsers never
connect to this table.

## Apply the migration

After the Supabase project exists, copy the database connection string
(Project Settings, Database, URI). Put it in the API host as
`CACHE_DATABASE_URL`. Do not commit it.

```
cd api
python3 -m pip install -r requirements.txt
CACHE_DATABASE_URL='postgresql://...' python3 apply_cache_migration.py
```

The same SQL also runs on local Postgres. It creates `anon`,
`authenticated`, and `service_role` only when those roles are missing.

## Copy saved files from a laptop

```
CACHE_DATABASE_URL='postgresql://...' python3 import_file_cache.py --from /path/to/api/.cache
```

Then set `CACHE_BACKEND=supabase` on the API. Leave `ASSIST_MODE` unset
until ASSIST grants permission.
