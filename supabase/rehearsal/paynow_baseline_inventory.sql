-- Read-only catalog inventory for comparing the Paynow/finance baseline
-- between staging, production, and an isolated PostgreSQL rehearsal database.
-- Run separately against each target with psql; never paste credentials here.
WITH target_relations AS (
    SELECT unnest(ARRAY[
        'public.paynow_attempts',
        'public.payments',
        'public.payment_allocations',
        'public.receipts',
        'public.invoices',
        'public.students'
    ]) AS qualified_name
),
resolved AS (
    SELECT qualified_name, to_regclass(qualified_name) AS relation
    FROM target_relations
)
SELECT
    current_database() AS database_name,
    current_setting('server_version') AS postgres_version,
    r.qualified_name,
    r.relation IS NOT NULL AS relation_exists,
    c.relrowsecurity AS rls_enabled,
    c.relforcerowsecurity AS force_rls,
    CASE WHEN c.oid IS NOT NULL AND EXISTS (
        SELECT 1 FROM pg_roles WHERE rolname = 'anon'
    ) THEN has_table_privilege('anon', c.oid, 'SELECT') END AS anon_select,
    CASE WHEN c.oid IS NOT NULL AND EXISTS (
        SELECT 1 FROM pg_roles WHERE rolname = 'authenticated'
    ) THEN has_table_privilege('authenticated', c.oid, 'SELECT') END AS authenticated_select,
    CASE WHEN c.oid IS NOT NULL AND EXISTS (
        SELECT 1 FROM pg_roles WHERE rolname = 'service_role'
    ) THEN has_table_privilege('service_role', c.oid, 'SELECT') END AS service_role_select,
    COALESCE((
        SELECT jsonb_agg(
            jsonb_build_object(
                'name', con.conname,
                'type', con.contype,
                'definition', pg_get_constraintdef(con.oid)
            ) ORDER BY con.conname
        )
        FROM pg_constraint con
        WHERE con.conrelid = c.oid
    ), '[]'::jsonb) AS constraints,
    COALESCE((
        SELECT jsonb_agg(
            jsonb_build_object(
                'name', col.column_name,
                'type', col.data_type,
                'nullable', col.is_nullable
            ) ORDER BY col.ordinal_position
        )
        FROM information_schema.columns col
        WHERE col.table_schema = split_part(r.qualified_name, '.', 1)
          AND col.table_name = split_part(r.qualified_name, '.', 2)
    ), '[]'::jsonb) AS columns,
    COALESCE((
        SELECT jsonb_agg(
            jsonb_build_object(
                'name', idx.relname,
                'definition', pg_get_indexdef(i.indexrelid)
            ) ORDER BY idx.relname
        )
        FROM pg_index i
        JOIN pg_class idx ON idx.oid = i.indexrelid
        WHERE i.indrelid = c.oid
    ), '[]'::jsonb) AS indexes,
    COALESCE((
        SELECT jsonb_agg(
            jsonb_build_object(
                'name', pol.policyname,
                'roles', pol.roles,
                'command', pol.cmd,
                'using', pol.qual,
                'with_check', pol.with_check
            ) ORDER BY pol.policyname
        )
        FROM pg_policies pol
        WHERE pol.schemaname = split_part(r.qualified_name, '.', 1)
          AND pol.tablename = split_part(r.qualified_name, '.', 2)
    ), '[]'::jsonb) AS policies,
    COALESCE((
        SELECT jsonb_agg(
            jsonb_build_object(
                'role', roles.role_name,
                'select', has_table_privilege(roles.role_name, c.oid, 'SELECT'),
                'insert', has_table_privilege(roles.role_name, c.oid, 'INSERT'),
                'update', has_table_privilege(roles.role_name, c.oid, 'UPDATE'),
                'delete', has_table_privilege(roles.role_name, c.oid, 'DELETE'),
                'references', has_table_privilege(roles.role_name, c.oid, 'REFERENCES'),
                'trigger', has_table_privilege(roles.role_name, c.oid, 'TRIGGER'),
                'truncate', has_table_privilege(roles.role_name, c.oid, 'TRUNCATE')
            ) ORDER BY roles.role_name
        )
        FROM unnest(ARRAY['anon', 'authenticated', 'service_role']) AS roles(role_name)
        WHERE c.oid IS NOT NULL
          AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = roles.role_name)
    ), '[]'::jsonb) AS effective_role_privileges
FROM resolved r
LEFT JOIN pg_class c ON c.oid = r.relation
ORDER BY r.qualified_name;
