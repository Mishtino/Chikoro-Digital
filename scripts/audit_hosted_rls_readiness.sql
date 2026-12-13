-- Read-only hosted RLS readiness inventory.
-- Run separately against staging and production with a catalog-readable role.
-- This query performs no DDL, DML, role changes, or migration operations.
WITH public_tables AS (
    SELECT
        n.nspname AS schema_name,
        c.relname AS table_name,
        c.relrowsecurity AS rls_enabled,
        c.relforcerowsecurity AS force_rls,
        pg_get_userbyid(c.relowner) AS table_owner
    FROM pg_class AS c
    JOIN pg_namespace AS n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
      AND c.relkind IN ('r', 'p')
)
SELECT
    t.schema_name,
    t.table_name,
    t.table_owner,
    t.rls_enabled,
    t.force_rls,
    COUNT(p.policyname)::integer AS policy_count,
    COALESCE(
        array_agg(p.policyname::text ORDER BY p.policyname)
            FILTER (WHERE p.policyname IS NOT NULL),
        ARRAY[]::text[]
    ) AS policy_names,
    has_table_privilege('anon', format('%I.%I', t.schema_name, t.table_name), 'SELECT') AS anon_select,
    has_table_privilege('anon', format('%I.%I', t.schema_name, t.table_name), 'INSERT') AS anon_insert,
    has_table_privilege('anon', format('%I.%I', t.schema_name, t.table_name), 'UPDATE') AS anon_update,
    has_table_privilege('anon', format('%I.%I', t.schema_name, t.table_name), 'DELETE') AS anon_delete,
    has_table_privilege('anon', format('%I.%I', t.schema_name, t.table_name), 'TRUNCATE') AS anon_truncate,
    has_table_privilege('anon', format('%I.%I', t.schema_name, t.table_name), 'REFERENCES') AS anon_references,
    has_table_privilege('anon', format('%I.%I', t.schema_name, t.table_name), 'TRIGGER') AS anon_trigger,
    has_table_privilege('authenticated', format('%I.%I', t.schema_name, t.table_name), 'SELECT') AS authenticated_select,
    has_table_privilege('authenticated', format('%I.%I', t.schema_name, t.table_name), 'INSERT') AS authenticated_insert,
    has_table_privilege('authenticated', format('%I.%I', t.schema_name, t.table_name), 'UPDATE') AS authenticated_update,
    has_table_privilege('authenticated', format('%I.%I', t.schema_name, t.table_name), 'DELETE') AS authenticated_delete,
    has_table_privilege('authenticated', format('%I.%I', t.schema_name, t.table_name), 'TRUNCATE') AS authenticated_truncate,
    has_table_privilege('authenticated', format('%I.%I', t.schema_name, t.table_name), 'REFERENCES') AS authenticated_references,
    has_table_privilege('authenticated', format('%I.%I', t.schema_name, t.table_name), 'TRIGGER') AS authenticated_trigger,
    has_table_privilege('service_role', format('%I.%I', t.schema_name, t.table_name), 'SELECT') AS service_role_select,
    has_table_privilege('service_role', format('%I.%I', t.schema_name, t.table_name), 'INSERT') AS service_role_insert,
    has_table_privilege('service_role', format('%I.%I', t.schema_name, t.table_name), 'UPDATE') AS service_role_update,
    has_table_privilege('service_role', format('%I.%I', t.schema_name, t.table_name), 'DELETE') AS service_role_delete,
    has_table_privilege('service_role', format('%I.%I', t.schema_name, t.table_name), 'TRUNCATE') AS service_role_truncate,
    has_table_privilege('service_role', format('%I.%I', t.schema_name, t.table_name), 'REFERENCES') AS service_role_references,
    has_table_privilege('service_role', format('%I.%I', t.schema_name, t.table_name), 'TRIGGER') AS service_role_trigger
FROM public_tables AS t
LEFT JOIN pg_policies AS p
    ON p.schemaname = t.schema_name
   AND p.tablename = t.table_name
GROUP BY
    t.schema_name, t.table_name, t.table_owner, t.rls_enabled, t.force_rls
ORDER BY t.table_name;
