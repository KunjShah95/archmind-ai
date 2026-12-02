-- ArchMind AI — ROLLBACK of revisions 6c, 6b and 6a (equivalent to: alembic downgrade 5b_fix_audit_logs_metadata).
-- DESTRUCTIVE: drops the A2A, LLM keys/preferences/usage and workspace_quotas tables and ALL their data
-- (including stored encrypted API keys). Take a backup first. One transaction; aborts if not at 6c.
BEGIN;
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM alembic_version WHERE version_num = '6c_align_schema_with_models') THEN
    RAISE EXCEPTION 'database is not at 6c_align_schema_with_models';
  END IF;
END $$;
DROP TABLE IF EXISTS public.workspace_quotas;
DROP TABLE IF EXISTS public.llm_usage;
DROP TABLE IF EXISTS public.user_llm_preferences;
DROP TABLE IF EXISTS public.user_llm_keys;
DROP TABLE IF EXISTS public.agent_facts;
DROP TABLE IF EXISTS public.agent_questions;
DROP TABLE IF EXISTS public.agent_messages;
DROP TABLE IF EXISTS public.agent_sessions;
UPDATE alembic_version SET version_num = '5b_fix_audit_logs_metadata' WHERE version_num = '6c_align_schema_with_models';
COMMIT;
