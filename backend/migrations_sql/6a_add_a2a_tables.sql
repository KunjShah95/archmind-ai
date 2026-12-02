-- ArchMind AI — standalone SQL for Alembic revision 6a_add_a2a_tables (previous: 5b_fix_audit_logs_metadata)
-- Equivalent to: alembic upgrade 6a_add_a2a_tables   Generated from a real PostgreSQL 16 database; safe to review.
-- Runs in one transaction and aborts (changing nothing) if already applied or if the DB is not at 5b_fix_audit_logs_metadata.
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
