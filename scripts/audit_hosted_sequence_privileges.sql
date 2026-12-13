-- Read-only inventory of PostgreSQL sequence privileges in public.
-- Run separately against staging and production with a catalog-readable role.
-- This query performs no DDL, DML, grants, role changes, or migrations.
WITH public_sequences AS (
    SELECT
        n.nspname AS schema_name,
        c.relname AS sequence_name,
        pg_get_userbyid(c.relowner) AS sequence_owner
    FROM pg_class AS c
    JOIN pg_namespace AS n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
      AND c.relkind = 'S'
)
SELECT
    s.schema_name,
    s.sequence_name,
    s.sequence_owner,
    has_sequence_privilege('anon', format('%I.%I', s.schema_name, s.sequence_name), 'USAGE') AS anon_usage,
    has_sequence_privilege('anon', format('%I.%I', s.schema_name, s.sequence_name), 'SELECT') AS anon_select,
    has_sequence_privilege('anon', format('%I.%I', s.schema_name, s.sequence_name), 'UPDATE') AS anon_update,
    has_sequence_privilege('authenticated', format('%I.%I', s.schema_name, s.sequence_name), 'USAGE') AS authenticated_usage,
    has_sequence_privilege('authenticated', format('%I.%I', s.schema_name, s.sequence_name), 'SELECT') AS authenticated_select,
    has_sequence_privilege('authenticated', format('%I.%I', s.schema_name, s.sequence_name), 'UPDATE') AS authenticated_update,
    has_sequence_privilege('service_role', format('%I.%I', s.schema_name, s.sequence_name), 'USAGE') AS service_role_usage,
    has_sequence_privilege('service_role', format('%I.%I', s.schema_name, s.sequence_name), 'SELECT') AS service_role_select,
    has_sequence_privilege('service_role', format('%I.%I', s.schema_name, s.sequence_name), 'UPDATE') AS service_role_update
FROM public_sequences AS s
ORDER BY s.sequence_name;
