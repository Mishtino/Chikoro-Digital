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

-- 4) Explicit command-coverage matrix for the authenticated database role.
--    ALL policies count toward each command. PUBLIC-targeted policies and
--    policies granted to roles inherited by authenticated also apply.
--    This is a coverage diagnostic only: inspect USING/WITH CHECK above
--    and prove school isolation with two-school tests before accepting it.
WITH required(table_name) AS (
    VALUES ('invoices'), ('payments'), ('payment_allocations')
),
commands(command_name, command_code) AS (
    VALUES
        ('SELECT', 'r'),
        ('INSERT', 'a'),
        ('UPDATE', 'w'),
        ('DELETE', 'd')
)
SELECT
    required.table_name,
    commands.command_name,
    COUNT(policy.oid)::INTEGER AS applicable_policy_count,
    COUNT(policy.oid) > 0 AS has_applicable_policy
FROM required
CROSS JOIN commands
LEFT JOIN pg_class relation
    ON relation.relname = required.table_name
   AND relation.relnamespace = 'public'::regnamespace
   AND relation.relkind IN ('r', 'p')
LEFT JOIN pg_policy policy
    ON policy.polrelid = relation.oid
   AND policy.polcmd::TEXT IN (commands.command_code, '*')
   AND EXISTS (
       SELECT 1
       FROM unnest(policy.polroles) AS target_role(role_oid)
       WHERE CASE
           WHEN target_role.role_oid = 0::OID THEN TRUE
           ELSE COALESCE(
               pg_has_role(
                   to_regrole('authenticated')::OID,
                   target_role.role_oid,
                   'MEMBER'
               ),
               FALSE
           )
       END
   )
GROUP BY required.table_name, commands.command_name
ORDER BY required.table_name, commands.command_name;
