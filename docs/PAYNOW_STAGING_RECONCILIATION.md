# Paynow staging reconciliation proposal

**Status:** proposed only; not applied to any hosted database.

## Verified live discrepancy (15 December 2026)

A read-only PostgreSQL catalog query returned no `public.paynow_attempts` relation in the staging project `ysshhqbemywakuahhazb`. The production project `xivzduvqpuqbecskxaoj` contains the table.

The production table has the 14 ORM columns, including `amount NUMERIC(12,2)`, `currency VARCHAR(3)`, `status VARCHAR(20)`, nullable student/invoice links, and timezone-aware timestamps.

The production catalog currently reports:
- Foreign keys: `school_id -> schools.id`, `invoice_id -> invoices.id`.
- Secondary indexes: `ix_paynow_attempts_school_id`, `ix_paynow_attempts_reference`.
- No student_id foreign key and no student_id/invoice_id lookup indexes.

The canonical schema/model and the isolated CI contract add a student foreign key and student/invoice lookup indexes. Those are deliberate integrity/performance hardening deltas, not a byte-for-byte copy of today's production catalog. They must remain visible in release review; staging must not be called production-parity until production has a separately reviewed migration for the same target contract.

## Proposed migration

`20261215_create_paynow_attempts_staging.sql` creates the absent table using the canonical model contract. It:
- Requires schools, students and invoices to exist.
- Refuses to run if `paynow_attempts` already exists, forcing manual inspection of partial/drifted objects.
- Creates the table and four named lookup indexes.
- Does not drop, rewrite or backfill existing financial rows.

The migration is additive and intentionally not idempotent: a repeat application fails closed rather than assuming an existing object is correct.

## Required staging preflight and postflight

Before an authorized staging application:
1. Export/retain a schema and data backup under the team's approved process.
2. Re-run the catalog query and confirm the table is still absent.
3. Confirm the three referenced tables and integer primary keys exist.
4. Confirm the migration target is the staging project, not production.
5. Review the proposed student foreign key against existing student lifecycle and deletion behavior.

After a separately authorized staging application:
1. Verify all 14 columns, types, defaults and nullability.
2. Verify all three foreign keys and four lookup indexes.
3. Verify the serial sequence is owned by `id` and inserts generate IDs.
4. Verify no pre-existing financial rows were changed (the table was absent at preflight).
5. Run API, RLS and cross-school authorization rehearsals.

## Production gate

This proposal is **not** authorization to apply the migration. Production remains HOLD. Before production can adopt the canonical target, prepare and review a separate additive production migration that accounts for the current missing student foreign key and two lookup indexes, validates existing data, and rehearses rollback without deleting financial records.
