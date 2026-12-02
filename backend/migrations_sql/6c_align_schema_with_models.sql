-- ArchMind AI — standalone SQL for Alembic revision 6c_align_schema_with_models (previous: 6b_add_llm_keys_prefs_usage)
-- Equivalent to: alembic upgrade 6c_align_schema_with_models   Generated from a real PostgreSQL 16 database; safe to review.
-- Runs in one transaction and aborts (changing nothing) if already applied or if the DB is not at 6b_add_llm_keys_prefs_usage.
BEGIN;
DO $$ BEGIN
  IF to_regclass('public.workspace_quotas') IS NOT NULL THEN RAISE EXCEPTION '6c_align_schema_with_models looks already applied (workspace_quotas exists)'; END IF;
  IF NOT EXISTS (SELECT 1 FROM alembic_version WHERE version_num = '6b_add_llm_keys_prefs_usage') THEN RAISE EXCEPTION 'database is not at 6b_add_llm_keys_prefs_usage'; END IF;
END $$;
CREATE TABLE public.workspace_quotas (
    workspace_id uuid NOT NULL,
    max_analyses integer DEFAULT 10 NOT NULL,
    current_analyses integer DEFAULT 0 NOT NULL
);
ALTER TABLE ONLY public.workspace_quotas
    ADD CONSTRAINT workspace_quotas_pkey PRIMARY KEY (workspace_id);
ALTER TABLE ONLY public.workspace_quotas
    ADD CONSTRAINT workspace_quotas_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;
-- Backfill NULLs, then require NOT NULL (matches the models)
UPDATE public.agent_sessions SET base_scores = '{}' WHERE base_scores IS NULL;
ALTER TABLE public.agent_sessions ALTER COLUMN base_scores SET NOT NULL;
UPDATE public.agent_sessions SET score_deltas = '{}' WHERE score_deltas IS NULL;
ALTER TABLE public.agent_sessions ALTER COLUMN score_deltas SET NOT NULL;
UPDATE public.agent_sessions SET final_scores = '{}' WHERE final_scores IS NULL;
ALTER TABLE public.agent_sessions ALTER COLUMN final_scores SET NOT NULL;
UPDATE public.agent_sessions SET state = '{}' WHERE state IS NULL;
ALTER TABLE public.agent_sessions ALTER COLUMN state SET NOT NULL;
UPDATE public.agent_messages SET node_ids = '[]' WHERE node_ids IS NULL;
ALTER TABLE public.agent_messages ALTER COLUMN node_ids SET NOT NULL;
UPDATE public.agent_questions SET node_ids = '[]' WHERE node_ids IS NULL;
ALTER TABLE public.agent_questions ALTER COLUMN node_ids SET NOT NULL;
UPDATE public.agent_facts SET node_ids = '[]' WHERE node_ids IS NULL;
ALTER TABLE public.agent_facts ALTER COLUMN node_ids SET NOT NULL;
UPDATE alembic_version SET version_num = '6c_align_schema_with_models' WHERE version_num = '6b_add_llm_keys_prefs_usage';
COMMIT;
