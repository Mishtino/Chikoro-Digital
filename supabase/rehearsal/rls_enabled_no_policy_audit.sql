-- Read-only audit: public tables with RLS enabled but no policies.
-- Run against staging first, then production. This script makes no changes.
BEGIN READ ONLY;

SELECT
  n.nspname AS schema_name,
  c.relname AS table_name,
  c.relkind AS relation_kind,
  c.relrowsecurity AS rls_enabled,
  c.relforcerowsecurity AS force_rls,
  pg_get_userbyid(c.relowner) AS owner,
  count(p.polname)::integer AS policy_count,
  has_table_privilege('anon', c.oid, 'SELECT') AS anon_select,
  has_table_privilege('authenticated', c.oid, 'SELECT') AS authenticated_select
FROM pg_class AS c
JOIN pg_namespace AS n ON n.oid = c.relnamespace
LEFT JOIN pg_policy AS p ON p.polrelid = c.oid
WHERE n.nspname = 'public'
  AND c.relkind IN ('r', 'p')
  AND c.relrowsecurity
GROUP BY n.nspname, c.oid, c.relname, c.relkind,
         c.relrowsecurity, c.relforcerowsecurity, c.relowner
HAVING count(p.polname) = 0
ORDER BY c.relname;

ROLLBACK;
