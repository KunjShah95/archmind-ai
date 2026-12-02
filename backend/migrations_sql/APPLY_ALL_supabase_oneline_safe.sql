/* ============================================================================ */
/* ArchMind AI — ALL new migrations in one file, for the Supabase SQL editor. */
/* */
/* IMPORTANT: this is SQL. Do NOT paste backend/alembic/versions/*.py into the */
/* SQL editor — those are Python Alembic scripts and fail with: */
/*   ERROR: 42601: syntax error at or near "from" */
/* */
/* Run this file top-to-bottom in the Supabase SQL editor (or psql). */
/* It applies 6a -> 6b -> 6c -> RLS hardening, then runs read-only checks. */
/* Each migration is one transaction and aborts without changes if already */
/* applied or if the database is at an unexpected revision. */
/* */
/* Before running: take a backup. To see the current revision, run: */
/*   SELECT version_num FROM public.alembic_version; */
/* Expected starting point: 5b_fix_audit_logs_metadata. */
/* ============================================================================ */

/* 0. Bootstrap the Alembic version table ONLY if it is missing AND the 5b */
/*    schema is actually present (audit_logs.event_metadata). If your DB is at */
/*    an older revision, the guards below stop safely — use Alembic instead. */
CREATE TABLE IF NOT EXISTS public.alembic_version (
    version_num character varying(32) NOT NULL PRIMARY KEY
);
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM public.alembic_version)
     AND to_regclass('public.audit_logs') IS NOT NULL
     AND EXISTS (
       SELECT 1 FROM information_schema.columns
       WHERE table_schema = 'public'
         AND table_name = 'audit_logs'
         AND column_name = 'event_metadata'
     )
  THEN
    INSERT INTO public.alembic_version (version_num)
    VALUES ('5b_fix_audit_logs_metadata');
  END IF;
END $$;

/* ============================================================================ */
/* 6a_add_a2a_tables */
/* ============================================================================ */
BEGIN;
DO $$ BEGIN
  IF to_regclass('public.agent_sessions') IS NOT NULL THEN RAISE EXCEPTION '6a_add_a2a_tables looks already applied (agent_sessions exists)'; END IF;
  IF NOT EXISTS (SELECT 1 FROM alembic_version WHERE version_num = '5b_fix_audit_logs_metadata') THEN RAISE EXCEPTION 'database is not at 5b_fix_audit_logs_metadata'; END IF;
END $$;
CREATE TABLE public.agent_facts (
    id uuid NOT NULL,
    analysis_id uuid NOT NULL,
    session_id uuid,
    key character varying(128) NOT NULL,
    agent character varying(32) NOT NULL,
    question text NOT NULL,
    answer text NOT NULL,
    node_ids json,
    sentiment integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone NOT NULL
);
CREATE TABLE public.agent_messages (
    id character varying(64) NOT NULL,
    session_id uuid NOT NULL,
    seq integer NOT NULL,
    round integer DEFAULT 1 NOT NULL,
    sender character varying(32) NOT NULL,
    recipient character varying(32) DEFAULT 'all'::character varying NOT NULL,
    type character varying(32) NOT NULL,
    content text NOT NULL,
    node_ids json,
    score_delta json,
    created_at timestamp with time zone NOT NULL
);
CREATE TABLE public.agent_questions (
    id character varying(64) NOT NULL,
    session_id uuid NOT NULL,
    seq integer DEFAULT 0 NOT NULL,
    key character varying(128) NOT NULL,
    agent character varying(32) NOT NULL,
    question text NOT NULL,
    node_ids json,
    answered boolean DEFAULT false NOT NULL,
    answer text,
    answered_at timestamp with time zone
);
CREATE TABLE public.agent_sessions (
    id uuid NOT NULL,
    analysis_id uuid NOT NULL,
    user_id uuid,
    status character varying(32) DEFAULT 'running'::character varying NOT NULL,
    rounds integer DEFAULT 3 NOT NULL,
    topic text,
    base_scores json,
    score_deltas json,
    final_scores json,
    verdict json,
    state json,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);
ALTER TABLE ONLY public.agent_facts
    ADD CONSTRAINT agent_facts_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.agent_messages
    ADD CONSTRAINT agent_messages_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.agent_questions
    ADD CONSTRAINT agent_questions_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.agent_sessions
    ADD CONSTRAINT agent_sessions_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.agent_facts
    ADD CONSTRAINT uq_agent_fact_key UNIQUE (analysis_id, key);
ALTER TABLE ONLY public.agent_messages
    ADD CONSTRAINT uq_agent_message_seq UNIQUE (session_id, seq);
CREATE INDEX ix_agent_facts_analysis_id ON public.agent_facts USING btree (analysis_id);
CREATE INDEX ix_agent_messages_session_id ON public.agent_messages USING btree (session_id);
CREATE INDEX ix_agent_questions_session_id ON public.agent_questions USING btree (session_id);
CREATE INDEX ix_agent_sessions_analysis_id ON public.agent_sessions USING btree (analysis_id);
CREATE INDEX ix_agent_sessions_created_at ON public.agent_sessions USING btree (created_at);
ALTER TABLE ONLY public.agent_facts
    ADD CONSTRAINT agent_facts_analysis_id_fkey FOREIGN KEY (analysis_id) REFERENCES public.analyses(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.agent_messages
    ADD CONSTRAINT agent_messages_session_id_fkey FOREIGN KEY (session_id) REFERENCES public.agent_sessions(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.agent_questions
    ADD CONSTRAINT agent_questions_session_id_fkey FOREIGN KEY (session_id) REFERENCES public.agent_sessions(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.agent_sessions
    ADD CONSTRAINT agent_sessions_analysis_id_fkey FOREIGN KEY (analysis_id) REFERENCES public.analyses(id) ON DELETE CASCADE;
UPDATE alembic_version SET version_num = '6a_add_a2a_tables' WHERE version_num = '5b_fix_audit_logs_metadata';
COMMIT;

/* ============================================================================ */
/* 6b_add_llm_keys_prefs_usage */
/* ============================================================================ */
BEGIN;
DO $$ BEGIN
  IF to_regclass('public.user_llm_keys') IS NOT NULL THEN RAISE EXCEPTION '6b_add_llm_keys_prefs_usage looks already applied (user_llm_keys exists)'; END IF;
  IF NOT EXISTS (SELECT 1 FROM alembic_version WHERE version_num = '6a_add_a2a_tables') THEN RAISE EXCEPTION 'database is not at 6a_add_a2a_tables'; END IF;
END $$;
CREATE TABLE public.llm_usage (
    id uuid NOT NULL,
    user_id uuid,
    analysis_id uuid,
    provider character varying(32) NOT NULL,
    model character varying(128) NOT NULL,
    tier character varying(16) NOT NULL,
    task character varying(48) NOT NULL,
    tokens_in integer DEFAULT 0 NOT NULL,
    tokens_out integer DEFAULT 0 NOT NULL,
    est_cost_usd double precision DEFAULT '0'::double precision NOT NULL,
    heavy_cost_usd double precision DEFAULT '0'::double precision NOT NULL,
    byok boolean DEFAULT false NOT NULL,
    latency_ms integer DEFAULT 0 NOT NULL,
    ok boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone NOT NULL
);
CREATE TABLE public.user_llm_keys (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    provider character varying(32) NOT NULL,
    label character varying(128),
    encrypted_key text NOT NULL,
    key_hint character varying(8),
    base_url character varying(512),
    models_json json,
    status character varying(16) DEFAULT 'active'::character varying NOT NULL,
    last_used_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL
);
CREATE TABLE public.user_llm_preferences (
    user_id uuid NOT NULL,
    cost_mode character varying(16) DEFAULT 'auto'::character varying NOT NULL,
    monthly_budget_usd double precision,
    byok_only boolean DEFAULT false NOT NULL
);
ALTER TABLE ONLY public.llm_usage
    ADD CONSTRAINT llm_usage_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.user_llm_keys
    ADD CONSTRAINT user_llm_keys_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.user_llm_preferences
    ADD CONSTRAINT user_llm_preferences_pkey PRIMARY KEY (user_id);
CREATE INDEX ix_llm_usage_analysis_id ON public.llm_usage USING btree (analysis_id);
CREATE INDEX ix_llm_usage_user_id_created_at ON public.llm_usage USING btree (user_id, created_at);
CREATE INDEX ix_user_llm_keys_user_id ON public.user_llm_keys USING btree (user_id);
ALTER TABLE ONLY public.llm_usage
    ADD CONSTRAINT llm_usage_analysis_id_fkey FOREIGN KEY (analysis_id) REFERENCES public.analyses(id) ON DELETE SET NULL;
ALTER TABLE ONLY public.llm_usage
    ADD CONSTRAINT llm_usage_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.profiles(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.user_llm_keys
    ADD CONSTRAINT user_llm_keys_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.profiles(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.user_llm_preferences
    ADD CONSTRAINT user_llm_preferences_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.profiles(id) ON DELETE CASCADE;
UPDATE alembic_version SET version_num = '6b_add_llm_keys_prefs_usage' WHERE version_num = '6a_add_a2a_tables';
COMMIT;

/* ============================================================================ */
/* 6c_align_schema_with_models */
/* ============================================================================ */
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
/* Backfill NULLs, then require NOT NULL (matches the ORM models) */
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

/* ============================================================================ */
/* 6x_supabase_enable_rls (recommended — protects encrypted BYOK keys) */
/* ============================================================================ */
BEGIN;
ALTER TABLE public.user_llm_keys        ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_llm_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.llm_usage            ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_sessions       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_messages       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_questions      ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_facts          ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workspace_quotas     ENABLE ROW LEVEL SECURITY;
DO $$
DECLARE r text; t text;
BEGIN
  FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
      FOREACH t IN ARRAY ARRAY['user_llm_keys','user_llm_preferences','llm_usage','agent_sessions',
                               'agent_messages','agent_questions','agent_facts','workspace_quotas'] LOOP
        EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', t, r);
      END LOOP;
    END IF;
  END LOOP;
END $$;
COMMIT;

/* ============================================================================ */
/* VERIFY (read-only). Expected: revision 6c; 8 tables with rls_enabled = true; */
/* 0 nullable JSON columns; 0 plaintext-looking keys. */
/* ============================================================================ */
SELECT version_num AS alembic_revision_should_be_6c FROM alembic_version;
SELECT c.relname AS table_name, c.relrowsecurity AS rls_enabled
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname = 'public' AND c.relkind = 'r'
   AND c.relname IN ('agent_sessions','agent_messages','agent_questions','agent_facts',
                     'user_llm_keys','user_llm_preferences','llm_usage','workspace_quotas')
 ORDER BY 1;
SELECT table_name, column_name FROM information_schema.columns
 WHERE table_schema='public' AND is_nullable='YES'
   AND ((table_name='agent_sessions' AND column_name IN ('base_scores','score_deltas','final_scores','state'))
     OR (table_name IN ('agent_messages','agent_questions','agent_facts') AND column_name='node_ids'));
SELECT count(*) AS plaintext_looking_keys_should_be_0 FROM public.user_llm_keys
 WHERE encrypted_key ~ '^(sk-|AIza|gsk_|nvapi-|hf_)';
