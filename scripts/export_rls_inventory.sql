-- Read-only export for scripts/audit_rls_inventory.py.
-- Run with a database role permitted to inspect pg_catalog. This query performs
-- no DDL, DML, grants, role changes, or writes.
WITH public_tables AS (
    SELECT
        c.oid,
        c.relname AS table_name,
        c.relrowsecurity AS rls_enabled,
        c.relforcerowsecurity AS force_rls
    FROM pg_class AS c
    JOIN pg_namespace AS n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
      AND c.relkind IN ('r', 'p')
),
table_inventory AS (
    SELECT
        t.table_name,
        t.rls_enabled,
        t.force_rls,
        (
            SELECT count(*)::integer
            FROM pg_policy AS p
            WHERE p.polrelid = t.oid
        ) AS policy_count,
        jsonb_build_object(
            'select', has_table_privilege('anon', t.oid, 'SELECT'),
            'insert', has_table_privilege('anon', t.oid, 'INSERT'),
            'update', has_table_privilege('anon', t.oid, 'UPDATE'),
            'delete', has_table_privilege('anon', t.oid, 'DELETE')
        ) AS anon_privileges,
        jsonb_build_object(
            'select', has_table_privilege('authenticated', t.oid, 'SELECT'),
            'insert', has_table_privilege('authenticated', t.oid, 'INSERT'),
            'update', has_table_privilege('authenticated', t.oid, 'UPDATE'),
            'delete', has_table_privilege('authenticated', t.oid, 'DELETE')
        ) AS authenticated_privileges
    FROM public_tables AS t
)
SELECT jsonb_build_object(
    'tables',
    COALESCE(
        (SELECT jsonb_agg(to_jsonb(i) ORDER BY i.table_name) FROM table_inventory AS i),
        '[]'::jsonb
    ),
    'schema_privileges',
    jsonb_build_object(
        'anon_create', has_schema_privilege('anon', 'public', 'CREATE'),
        'authenticated_create', has_schema_privilege('authenticated', 'public', 'CREATE')
    ),
    'runtime_role',
    COALESCE(
        (
            SELECT jsonb_build_object(
                'exists', true,
                'superuser', r.rolsuper,
                'bypass_rls', r.rolbypassrls,
                'can_login', r.rolcanlogin,
                'createdb', r.rolcreatedb,
                'createrole', r.rolcreaterole,
                'member_of_privileged_role', EXISTS (
                    SELECT 1
                    FROM pg_roles AS privileged
                    WHERE (privileged.rolsuper OR privileged.rolbypassrls)
                      AND pg_has_role(r.oid, privileged.oid, 'MEMBER')
                )
            )
            FROM pg_roles AS r
            WHERE r.rolname = 'chikoro_runtime'
        ),
        jsonb_build_object(
            'exists', false,
            'superuser', null,
            'bypass_rls', null,
            'can_login', null,
            'createdb', null,
            'createrole', null,
            'member_of_privileged_role', null
        )
    )
) AS inventory;
