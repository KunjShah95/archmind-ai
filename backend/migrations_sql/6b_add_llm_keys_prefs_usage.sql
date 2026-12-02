-- ArchMind AI — standalone SQL for Alembic revision 6b_add_llm_keys_prefs_usage (previous: 6a_add_a2a_tables)
-- Equivalent to: alembic upgrade 6b_add_llm_keys_prefs_usage   Generated from a real PostgreSQL 16 database; safe to review.
-- Runs in one transaction and aborts (changing nothing) if already applied or if the DB is not at 6a_add_a2a_tables.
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
