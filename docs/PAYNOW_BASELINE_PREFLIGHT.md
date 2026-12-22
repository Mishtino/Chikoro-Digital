# Paynow baseline preflight (read-only)

## Purpose

Compare the Paynow and core finance schema before rehearsing the proposed composite tenant constraints. This is a catalog-only inventory; it does not create, alter, grant, revoke, or modify database objects or rows.

## Live observation — 22 December 2026

The connected Supabase projects were inspected independently:

- **Chikoro Digital Staging** (`ysshhqbemywakuahhazb`, PostgreSQL 17.12): `to_regclass('public.paynow_attempts')` returned NULL.
- **Chikoro Prod** (`xivzduvqpuqbecskxaoj`, PostgreSQL 17.11): `public.paynow_attempts` exists. Its observed foreign keys are the legacy single-column constraints `paynow_attempts_invoice_id_fkey` and `paynow_attempts_school_id_fkey`; its primary key is `paynow_attempts_pkey`.

This is an observed environment difference, not an instruction to copy production data or apply the proposed migration. The staging baseline must be reconciled with the approved migration ledger before any DDL rehearsal.

## Procedure

1. Use a read-only database connection to staging.
2. Execute `supabase/rehearsal/paynow_baseline_inventory.sql` and save the output with the environment name, PostgreSQL version, and timestamp.
3. Repeat independently against production using a read-only connection. Never include connection strings, passwords, or access tokens in the evidence.
4. Compare relation presence, columns, constraints, indexes, RLS flags, and effective SELECT privileges.
5. Compare both outputs with the repository's canonical schema and the approved migration plan.
6. Only after the discrepancy is explained, rehearse the proposed migration against a disposable PostgreSQL 17 database or an explicitly approved staging clone.

## Acceptance gates

- The expected presence or absence of each relation is documented for each environment.
- Every legacy constraint is mapped to its proposed replacement or explicitly retained.
- Composite tenant constraints are validated against actual columns and key uniqueness.
- No orphaned, cross-school, or cross-student financial allocations exist before adding constraints.
- RLS state and effective grants are reviewed independently; RLS enabled is not equivalent to FORCE RLS.
- The rehearsal has a verified rollback path and leaves the source database unchanged.
- Production remains on HOLD until all coordinated release gates are independently signed off.

## Safety

The SQL file contains one SELECT statement over PostgreSQL catalogs and information_schema. It is not a migration. Do not run proposed migrations against production as part of this preflight.
