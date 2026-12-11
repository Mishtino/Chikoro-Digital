-- Chikoro Digital financial RLS staging acceptance (READ ONLY).
-- Run with a catalog-inspection account against the STAGING database only.
-- This script performs SELECTs only: it does not create roles, policies, grants,
-- tables, or migrations. A passing result is necessary but not sufficient for
-- release; verify the policy predicates with two real school fixtures as well.

-- 1) Required financial tables must exist, have RLS + FORCE RLS, and have
--    at least one policy. The policy inventory below must then be reviewed
--    for the expected school/tenant predicates and command coverage.
WITH required(table_name) AS (
    VALUES ('invoices'), ('payments'), ('payment_allocations')
)
SELECT
    required.table_name,
    (relation.oid IS NOT NULL) AS table_exists,
    COALESCE(relation.relrowsecurity, FALSE) AS rls_enabled,
    COALESCE(relation.relforcerowsecurity, FALSE) AS force_rls_enabled,
    COUNT(policy.oid)::INTEGER AS policy_count,
    (
        relation.oid IS NOT NULL
        AND relation.relrowsecurity
        AND relation.relforcerowsecurity
        AND COUNT(policy.oid) > 0
    ) AS catalog_gate_pass
FROM required
LEFT JOIN pg_namespace namespace
    ON namespace.nspname = 'public'
LEFT JOIN pg_class relation
    ON relation.relnamespace = namespace.oid
   AND relation.relname = required.table_name
   AND relation.relkind IN ('r', 'p')
LEFT JOIN pg_policy policy
    ON policy.polrelid = relation.oid
GROUP BY required.table_name, relation.oid,
         relation.relrowsecurity, relation.relforcerowsecurity
ORDER BY required.table_name;

-- 2) Inspect every policy's command, target roles, USING predicate and
--    WITH CHECK predicate. Review these expressions for school_id binding;
--    mere policy existence does not prove tenant isolation.
SELECT
    namespace.nspname AS schema_name,
    relation.relname AS table_name,
    policy.polname AS policy_name,
    CASE policy.polcmd
        WHEN '*' THEN 'ALL'
        WHEN 'r' THEN 'SELECT'
        WHEN 'a' THEN 'INSERT'
        WHEN 'w' THEN 'UPDATE'
        WHEN 'd' THEN 'DELETE'
        ELSE policy.polcmd::TEXT
    END AS command,
    ARRAY(
        SELECT CASE
            WHEN target_role = 0 THEN 'PUBLIC'
            ELSE COALESCE(
                (SELECT role_name.rolname
                 FROM pg_roles role_name
                 WHERE role_name.oid = target_role),
                '<missing-role>'
            )
        END
        FROM unnest(policy.polroles) AS target_role
    ) AS target_roles,
    pg_get_expr(policy.polqual, policy.polrelid) AS using_expression,
    pg_get_expr(policy.polwithcheck, policy.polrelid) AS with_check_expression
FROM pg_policy policy
JOIN pg_class relation ON relation.oid = policy.polrelid
JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
WHERE namespace.nspname = 'public'
  AND relation.relname IN ('invoices', 'payments', 'payment_allocations')
ORDER BY relation.relname, policy.polname;

-- 3) The restricted API role must exist, be able to log in, and must not
--    possess direct or inherited SUPERUSER/BYPASSRLS privileges.
SELECT
    (api_role.oid IS NOT NULL) AS role_present,
    COALESCE(api_role.rolcanlogin, FALSE) AS can_login,
    COALESCE(api_role.rolsuper, FALSE) AS direct_superuser,
    COALESCE(api_role.rolbypassrls, FALSE) AS direct_bypassrls,
    COALESCE((
        SELECT bool_or(pg_has_role(api_role.oid, elevated.oid, 'MEMBER'))
        FROM pg_roles elevated
        WHERE elevated.rolsuper
    ), FALSE) AS member_of_superuser_role,
    COALESCE((
        SELECT bool_or(pg_has_role(api_role.oid, elevated.oid, 'MEMBER'))
        FROM pg_roles elevated
        WHERE elevated.rolbypassrls
    ), FALSE) AS member_of_bypassrls_role,
    (
        api_role.oid IS NOT NULL
        AND api_role.rolcanlogin
        AND NOT api_role.rolsuper
        AND NOT api_role.rolbypassrls
        AND NOT COALESCE((
            SELECT bool_or(pg_has_role(api_role.oid, elevated.oid, 'MEMBER'))
            FROM pg_roles elevated
            WHERE elevated.rolsuper
        ), FALSE)
        AND NOT COALESCE((
            SELECT bool_or(pg_has_role(api_role.oid, elevated.oid, 'MEMBER'))
            FROM pg_roles elevated
            WHERE elevated.rolbypassrls
        ), FALSE)
    ) AS runtime_role_gate_pass
FROM (SELECT 1) AS seed
LEFT JOIN pg_roles api_role ON api_role.rolname = 'chikoro_api';


-- 4) Diagnostic policy coverage by table and command.
-- This is deliberately a REVIEW AID, not a semantic authorization proof:
-- matching the text "school_id" does not prove the predicate is correct.
-- Confirm each expression against two real school fixtures before acceptance.
WITH required(table_name) AS (
    VALUES ('invoices'), ('payments'), ('payment_allocations')
),
operations(operation, policy_command) AS (
    VALUES
        ('SELECT', 'r'::"char"),
        ('INSERT', 'a'::"char"),
        ('UPDATE', 'w'::"char"),
        ('DELETE', 'd'::"char")
),
policies AS (
    SELECT
        relation.relname AS table_name,
        policy.polcmd,
        policy.polroles,
        pg_get_expr(policy.polqual, policy.polrelid) AS using_expression,
        pg_get_expr(policy.polwithcheck, policy.polrelid) AS with_check_expression
    FROM pg_policy policy
    JOIN pg_class relation ON relation.oid = policy.polrelid
    JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
    WHERE namespace.nspname = 'public'
      AND relation.relname IN ('invoices', 'payments', 'payment_allocations')
)
SELECT
    required.table_name,
    operations.operation,
    COUNT(policies.table_name) > 0 AS has_command_policy,
    COALESCE(bool_or(
        0 = ANY(policies.polroles)
        OR EXISTS (
            SELECT 1
            FROM pg_roles api_role
            WHERE api_role.rolname = 'chikoro_api'
              AND api_role.oid = ANY(policies.polroles)
        )
    ), FALSE) AS targets_public_or_chikoro_api,
    COALESCE(bool_or(
        CASE operations.operation
            WHEN 'SELECT' THEN COALESCE(policies.using_expression, '') ILIKE '%school_id%'
            WHEN 'INSERT' THEN COALESCE(policies.with_check_expression, policies.using_expression, '') ILIKE '%school_id%'
            WHEN 'UPDATE' THEN
                COALESCE(policies.using_expression, '') ILIKE '%school_id%'
                AND COALESCE(policies.with_check_expression, '') ILIKE '%school_id%'
            WHEN 'DELETE' THEN COALESCE(policies.using_expression, '') ILIKE '%school_id%'
        END
    ), FALSE) AS mentions_school_scope_in_required_expression
FROM required
CROSS JOIN operations
LEFT JOIN policies
    ON policies.table_name = required.table_name
   AND policies.polcmd IN ('*'::"char", operations.policy_command)
GROUP BY required.table_name, operations.operation
ORDER BY required.table_name, operations.operation;
