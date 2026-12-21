-- Harden the existing Auth bootstrap trigger function without changing its behavior.
-- The function body fully qualifies public.profiles, so public is not needed in search_path.
BEGIN;

ALTER FUNCTION private.handle_new_auth_user()
  SET search_path = pg_catalog;

REVOKE ALL ON FUNCTION private.handle_new_auth_user()
  FROM PUBLIC, anon, authenticated;

REVOKE ALL ON SCHEMA private
  FROM PUBLIC, anon, authenticated;

COMMIT;
