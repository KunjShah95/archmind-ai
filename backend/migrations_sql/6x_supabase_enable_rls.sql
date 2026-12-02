-- ArchMind AI — Supabase hardening for the new tables (run AFTER 6a/6b/6c).
-- Why: Supabase exposes tables in the `public` schema through its auto-generated REST API.
-- With RLS enabled and NO policies, the anon/authenticated roles can read nothing.
-- The ArchMind backend connects with the database owner role (postgres), which bypasses RLS,
-- so the app keeps working. user_llm_keys stores (Fernet-encrypted) provider API keys, so this matters.
-- Idempotent: safe to run more than once.
BEGIN;
ALTER TABLE public.user_llm_keys        ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_llm_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.llm_usage            ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_sessions       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_messages       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_questions      ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_facts          ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workspace_quotas     ENABLE ROW LEVEL SECURITY;

-- Belt and braces: also remove direct table grants from the API roles when they exist (they do on Supabase).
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
