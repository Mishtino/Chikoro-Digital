-- Read-only runtime-role and financial RLS acceptance inventory.
-- Safe to run against Chikoro staging and production; this file performs SELECTs only.
-- It does not create roles, grant privileges, change policies, or apply migrations.
--
-- Expected before a restricted runtime cutover:
--   1. chikoro_runtime exists, can log in, is neither superuser nor BYPASSRLS.
--   2. It has no membership path to postgres, service_role, authenticator,
--      authenticated, or anon.
--   3. Every financial table has RLS enabled and FORCE RLS enabled.
--   4. Every financial table has reviewed, explicit policies.
--   5. Browser roles have no direct financial-table access.
--
-- A FAIL is an acceptance blocker, not an instruction to mutate the database.

WITH RECURSIVE
runtime_role AS (
  SELECT oid, rolname, rolcanlogin, rolsuper, rolbypassrls
  FROM pg_roles
  WHERE rolname = 'chikoro_runtime'
),
role_memberships AS (
  SELECT m.member, m.roleid, r.rolname AS granted_role
  FROM pg_auth_members m
  JOIN pg_roles r ON r.oid = m.roleid
  JOIN runtime_role rr ON rr.oid = m.member
  UNION
  SELECT m.member, m.roleid, r.rolname
  FROM pg_auth_members m
  JOIN pg_roles r ON r.oid = m.roleid
  JOIN role_memberships prior ON prior.member = m.roleid
),
financial_tables(table_name) AS (
  VALUES ('invoices'), ('payments'), ('payment_allocations'), ('paynow_attempts')
),
table_state AS (
  SELECT
    ft.table_name,
    c.oid,
    c.relrowsecurity AS rls_enabled,
    c.relforcerowsecurity AS force_rls,
    count(DISTINCT p.policyname) AS policy_count
  FROM financial_tables ft
  LEFT JOIN pg_class c
    ON c.relname = ft.table_name
   AND c.relnamespace = 'public'::regnamespace
   AND c.relkind IN ('r', 'p')
  LEFT JOIN pg_policies p
    ON p.schemaname = 'public'
   AND p.tablename = ft.table_name
  GROUP BY ft.table_name, c.oid, c.relrowsecurity, c.relforcerowsecurity
)
SELECT
  'runtime_role_exists' AS check_name,
  EXISTS (SELECT 1 FROM runtime_role)::text AS observed,
  'true' AS expected,
  CASE WHEN EXISTS (SELECT 1 FROM runtime_role) THEN 'PASS' ELSE 'FAIL' END AS result
UNION ALL
SELECT
  'runtime_role_login',
  COALESCE((SELECT rolcanlogin::text FROM runtime_role), 'role_absent'),
  'true',
  CASE WHEN COALESCE((SELECT rolcanlogin FROM runtime_role), false) THEN 'PASS' ELSE 'FAIL' END
UNION ALL
SELECT
  'runtime_role_not_superuser_or_bypassrls',
  COALESCE((SELECT (NOT rolsuper AND NOT rolbypassrls)::text FROM runtime_role), 'role_absent'),
  'true',
  CASE WHEN COALESCE((SELECT NOT rolsuper AND NOT rolbypassrls FROM runtime_role), false) THEN 'PASS' ELSE 'FAIL' END
UNION ALL
SELECT
  'runtime_role_no_elevated_membership',
  COALESCE((SELECT string_agg(granted_role, ', ' ORDER BY granted_role)
            FROM role_memberships
            WHERE granted_role IN ('postgres','service_role','authenticator','authenticated','anon')), 'none'),
  'none',
  CASE WHEN NOT EXISTS (
    SELECT 1 FROM role_memberships
    WHERE granted_role IN ('postgres','service_role','authenticator','authenticated','anon')
  ) THEN 'PASS' ELSE 'FAIL' END
UNION ALL
SELECT
  'financial_table_' || table_name || '_exists',
  (oid IS NOT NULL)::text,
  'true',
  CASE WHEN oid IS NOT NULL THEN 'PASS' ELSE 'FAIL' END
FROM table_state
UNION ALL
SELECT
  'financial_table_' || table_name || '_rls_and_force',
  CASE WHEN oid IS NULL THEN 'table_absent'
       ELSE 'rls=' || rls_enabled::text || ',force=' || force_rls::text END,
  'rls=true,force=true',
  CASE WHEN oid IS NOT NULL AND rls_enabled AND force_rls THEN 'PASS' ELSE 'FAIL' END
FROM table_state
UNION ALL
SELECT
  'financial_table_' || table_name || '_explicit_policy',
  policy_count::text,
  'at_least_one_reviewed_policy',
  CASE WHEN oid IS NOT NULL AND policy_count > 0 THEN 'REVIEW' ELSE 'FAIL' END
FROM table_state
ORDER BY check_name;
