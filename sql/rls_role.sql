-- ============================================================================================================
-- The restricted database role the app connects as when RLS is on. Run ONCE as the database owner, AFTER the app has created
-- its tables (deploy once normally) and after rls.sql. Replace CHANGE_ME_LONG_RANDOM with a long random password first.
--
-- Then in Vercel set:
--   DATABASE_URL        = connection string for sixty_app     (what the app uses all day; cannot bypass RLS or change tables)
--   ADMIN_DATABASE_URL  = connection string for the owner     (used ONLY when a deploy changes the tables, never for requests)
--   ENABLE_RLS          = 1
-- On Neon use the pooled host (-pooler) for DATABASE_URL.
-- ============================================================================================================
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'sixty_app') THEN
    CREATE ROLE sixty_app LOGIN PASSWORD 'CHANGE_ME_LONG_RANDOM' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
  END IF;
END $$;
GRANT USAGE ON SCHEMA public TO sixty_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO sixty_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO sixty_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO sixty_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO sixty_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO sixty_app;
