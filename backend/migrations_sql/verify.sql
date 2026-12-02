-- ArchMind AI — read-only checks to run after applying 6a, 6b, 6c (+ RLS file).
SELECT version_num AS alembic_revision_should_be_6c FROM alembic_version;
SELECT c.relname AS table_name, c.relrowsecurity AS rls_enabled
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname = 'public' AND c.relkind = 'r'
   AND c.relname IN ('agent_sessions','agent_messages','agent_questions','agent_facts',
                     'user_llm_keys','user_llm_preferences','llm_usage','workspace_quotas')
 ORDER BY 1;                       -- expect 8 rows (rls_enabled = true once the RLS file is applied)
SELECT table_name, column_name FROM information_schema.columns
 WHERE table_schema='public' AND is_nullable='YES'
   AND ((table_name='agent_sessions' AND column_name IN ('base_scores','score_deltas','final_scores','state'))
     OR (table_name IN ('agent_messages','agent_questions','agent_facts') AND column_name='node_ids'));  -- expect 0 rows
SELECT count(*) AS plaintext_looking_keys_should_be_0 FROM public.user_llm_keys
 WHERE encrypted_key ~ '^(sk-|AIza|gsk_|nvapi-|hf_)';
