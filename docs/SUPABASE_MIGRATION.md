# Applying the new database migrations to Supabase

Three new, separate Alembic migrations. Each can be applied or rolled back on its own.

| Revision | File | What it does |
|---|---|---|
| `6a_add_a2a_tables` | `backend/alembic/versions/6a_add_a2a_tables.py` | Agent debate tables: `agent_sessions`, `agent_messages`, `agent_questions`, `agent_facts` |
| `6b_add_llm_keys_prefs_usage` | `backend/alembic/versions/6b_add_llm_keys_prefs_usage.py` | BYOK + cost: `user_llm_keys` (encrypted keys), `user_llm_preferences`, `llm_usage` |
| `6c_align_schema_with_models` | `backend/alembic/versions/6c_align_schema_with_models.py` | `workspace_quotas` table; backfill + `NOT NULL` on the A2A JSON columns |

All were verified on a real PostgreSQL 16: full chain `upgrade head`, `downgrade`, re-upgrade, a NULL-backfill test,
and the SQL files below produce a schema identical to the Alembic-built one. Not run against your Supabase project (no access from the build sandbox).

## 0. Before you start
1. **Back up** (Supabase dashboard → Database → Backups, or `pg_dump`).
2. Check where production is:
   ```sql
   SELECT version_num FROM alembic_version;
   ```
   - `5b_fix_audit_logs_metadata` → continue below (the normal case).
   - Anything older → run **Option A** (Alembic) instead; it applies every missing revision in order.
   - Error "relation alembic_version does not exist" → the DB was not built by Alembic; use Option A on a copy first.

## Option A: Alembic (recommended)
Use a **direct or session-pooler** connection string (Project Settings → Database), not the transaction pooler.
```bash
cd backend
pip install -r requirements.txt
export DATABASE_URL='postgresql://postgres:<PASSWORD>@db.<project-ref>.supabase.co:5432/postgres'
alembic current            # should print 5b_fix_audit_logs_metadata
alembic upgrade head       # applies 6a -> 6b -> 6c
alembic heads              # exactly one: 6c_align_schema_with_models
```
Roll back one step: `alembic downgrade -1` (or `alembic downgrade 5b_fix_audit_logs_metadata` for all three).
Starting the API also runs `alembic upgrade head` through `init_db`.

## Option B: paste SQL in the Supabase SQL editor
There is also a **combined file** that runs everything above in the right order in one shot — you don't need the
individual files for that:

- `backend/migrations_sql/APPLY_ALL_supabase.sql` — paste as-is (keep line breaks intact).
- `backend/migrations_sql/APPLY_ALL_supabase_oneline_safe.sql` — same content but uses `/* */` block comments instead
  of `--` line comments, so it still works if the text gets flattened into a single line.

Just run one of them. Alternatively, run the individual files from `backend/migrations_sql/` **in order**. Each runs in one
transaction and aborts without changing anything if it was already applied or the DB is not at the expected revision.
1. `6a_add_a2a_tables.sql`
2. `6b_add_llm_keys_prefs_usage.sql`
3. `6c_align_schema_with_models.sql`
4. `6x_supabase_enable_rls.sql`  (**recommended**, see below)
5. `verify.sql`  (read-only checks; expected results are in the comments)

Rollback of all three: `rollback_6c_6b_6a.sql` (**destructive**, drops those tables and their data).

## Security: row-level security
Supabase exposes `public` tables through its REST API. `user_llm_keys` holds encrypted provider API keys, so
`6x_supabase_enable_rls.sql` enables RLS (with no policies) and revokes `anon`/`authenticated` grants on the new tables.
The ArchMind backend connects as the database owner, which bypasses RLS, so the app is unaffected. Consider enabling RLS on the
older tables as well (not changed here).

## Required server configuration (before users add keys)
The backend refuses to store keys (HTTP 503) when no master key is set in non-dev mode.
```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```
Set on your backend host (e.g. Render): `LLM_KEY_ENCRYPTION_KEYS=<that value>` and keep a copy in a password manager.
**If you lose it, stored user keys cannot be decrypted.** To rotate: set `LLM_KEY_ENCRYPTION_KEYS=<new>,<old>` (first encrypts, all decrypt),
then run `python -m scripts.rotate_llm_keys` from `backend/`, then drop `<old>`.
Also set a strong `DEV_JWT_SECRET` and keep `DEV_MODE` unset in production.

## Known notes
- Legacy tables `audit_events` and `finding_versions` and the `share_links` token unique constraint exist in the database but not in the models.
  They were left untouched on purpose (data-bearing / harmless), so `alembic check` still reports them.
- The new migrations use runtime inspection, so `alembic upgrade --sql` (offline SQL generation) is not supported; use the SQL files above.
