-- Read-only staging financial baseline reconciliation.
-- Run only against the dedicated Chikoro Digital Staging project.
-- This query does not create, alter, grant, or modify database objects or data.
--
-- Purpose:
--   Capture the applied Supabase migration ledger and the presence of all six
--   required financial relations before any proposed migration rehearsal.
--   A missing relation is a baseline discrepancy, not permission to create it.
--
-- Observed staging snapshot on 2026-12-31:
--   invoices             present
--   invoice_lines        present
--   payments             present
--   payment_allocations  present
--   receipts             present
--   paynow_attempts      missing
--   migration count      5
--
-- The snapshot is informational, not an acceptance shortcut. Re-run this
-- query before every rehearsal and compare the returned ledger with the
-- repository's proposed migration sequence. Do not apply migrations until
-- the baseline is explained and the staged migration is independently
-- reviewed for additive, idempotent, and rollback-safe behavior.

WITH required_tables(table_name) AS (
  VALUES
    ('invoices'),
    ('invoice_lines'),
    ('payments'),
    ('payment_allocations'),
    ('receipts'),
    ('paynow_attempts')
),
table_inventory AS (
  SELECT
    r.table_name,
    to_regclass(format('%I.%I', 'public', r.table_name)) IS NOT NULL AS exists_in_public
  FROM required_tables r
),
ledger AS (
  SELECT
    count(*)::integer AS migration_count,
    string_agg(version || ':' || name, E'\n' ORDER BY version) AS applied_migrations
  FROM supabase_migrations.schema_migrations
)
SELECT
  'financial_table' AS record_type,
  table_name AS item,
  CASE WHEN exists_in_public THEN 'present' ELSE 'missing' END AS observed
FROM table_inventory
UNION ALL
SELECT
  'migration_ledger',
  'applied_migration_count',
  migration_count::text
FROM ledger
UNION ALL
SELECT
  'migration_ledger',
  'applied_migrations',
  COALESCE(applied_migrations, '')
FROM ledger
ORDER BY record_type, item;
